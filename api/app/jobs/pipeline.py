"""Run one job: crawl (with extraction) → build the KB → write the report.

States follow ARCHITECTURE §4. Extraction happens inside the crawl, so there
is no separate ``extracting`` state. When no LLM provider can write the
report (none configured, quotas used up, time budget spent), the job ends
``completed_partial``: the knowledge base is still delivered.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from app.config import LLMConfig, Settings
from app.crawler.engine import CrawlError, crawl
from app.extract.kb import build_kb
from app.jobs.store import Job
from app.security.ssrf import Resolver, system_resolver
from app.summarize.factory import ByokKey, build_providers
from app.summarize.providers.base import LLMProvider
from app.summarize.report import write_report
from app.summarize.router import ChainExhaustedError, ProviderRouter

logger = logging.getLogger("app.jobs")

ProviderFactory = Callable[[LLMConfig, httpx.AsyncClient, ByokKey | None], list[LLMProvider]]

REPORT_UNAVAILABLE = (
    "The plain-language report could not be written: {reason} "
    "The developer knowledge base is ready."
)
NO_PROVIDER = "no AI provider is configured on this server."
CHAIN_EXHAUSTED = "the AI providers are busy or out of free quota right now ({detail})."
REPORT_TIMEOUT = "it took too long."
REPORT_FAILED = "something went wrong while writing it."
# Seconds kept back from the job budget so a slow report still leaves the KB deliverable.
REPORT_RESERVE_S = 2.0


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        *,
        resolver: Resolver = system_resolver,
        providers: ProviderFactory = build_providers,
    ) -> None:
        self.settings = settings
        self.resolver = resolver
        self.providers = providers
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, job: Job) -> None:
        task = asyncio.create_task(self.run(job), name=f"job-{job.id}")
        job.task = task
        self._tasks.add(task)  # keep a reference so the task is not garbage-collected
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def run(self, job: Job) -> None:
        log = {"job_id": job.id}
        logger.info("job started", extra={**log, "max_pages": job.request.max_pages})
        try:
            async with asyncio.timeout(self.settings.jobs.budget_s) as budget:
                await self._stages(job, budget)
        except TimeoutError:
            job.fail("job_timeout", "This website took too long to process.", _now())
        except CrawlError as exc:
            job.fail(exc.code, exc.message, _now())
        except asyncio.CancelledError:
            job.fail("server_restart", "The server stopped while processing this job.", _now())
            raise
        except Exception:
            logger.exception("job crashed", extra=log)
            job.fail(
                "internal_error", "Something went wrong while processing this website.", _now()
            )
        finally:
            job.byok = None  # wipe the visitor's key as soon as the job ends
            logger.info(
                "job finished",
                extra={
                    **log,
                    "state": job.state,
                    "code": job.error.code if job.error else None,
                    "pages": job.progress.pages_done,
                    "timings": {t.stage: t.duration_ms for t in job.timings},
                    "report": job.report is not None,
                },
            )

    async def _stages(self, job: Job, budget: asyncio.Timeout) -> None:
        request = job.request
        with job.stage("crawling"):
            result = await crawl(
                job.url,
                self.settings.crawl,
                max_pages=request.max_pages,
                max_depth=request.max_depth,
                resolver=self.resolver,
                on_progress=job.on_progress,
            )
        job.warnings.extend(result.warnings)
        job.progress.pages_done = len(result.pages)
        if not result.pages:
            job.fail("no_pages", "No readable pages were found on this website.", _now())
            return

        with job.stage("building_kb"):
            job.kb = await asyncio.to_thread(build_kb, result, self.settings.chunk)

        if not request.generate_report:
            job.finish("completed", _now())
            return
        with job.stage("summarizing"):
            reason = await self._summarize(job, budget)
        if reason is None:
            job.finish("completed", _now())
        else:
            job.warnings.append(REPORT_UNAVAILABLE.format(reason=reason))
            job.finish("completed_partial", _now())

    async def _summarize(self, job: Job, budget: asyncio.Timeout) -> str | None:
        """Write the report; return why it could not be written, or None on success."""
        assert job.kb is not None  # noqa: S101 - set by the previous stage
        config = self.settings.llm
        byok, job.byok = job.byok, None
        when = budget.when()
        deadline = None if when is None else when - REPORT_RESERVE_S
        async with httpx.AsyncClient() as client:
            chain = self.providers(config, client, byok)
            if not chain:
                return NO_PROVIDER
            router = ProviderRouter(chain, retries=config.retries, backoff_s=config.backoff_s)
            try:
                async with asyncio.timeout_at(deadline):
                    job.report = await write_report(
                        job.kb,
                        router,
                        config,
                        language=job.request.language,
                        length_tier=job.request.length_tier,
                    )
            except TimeoutError:
                return REPORT_TIMEOUT
            except ChainExhaustedError as exc:
                detail = ", ".join(f"{f.provider}: {f.reason}" for f in exc.failures)
                return CHAIN_EXHAUSTED.format(detail=detail)
            except Exception:
                logger.exception("report crashed", extra={"job_id": job.id})
                return REPORT_FAILED
            finally:
                logger.info(
                    "report stage",
                    extra={
                        "job_id": job.id,
                        "served": [f"{s.step}:{s.provider}" for s in router.served],
                        "skipped": router.skipped,
                    },
                )
            for name, reason in router.skipped.items():
                job.warnings.append(f"AI provider {name} was {reason}; another one was used.")
        return None


def _now() -> datetime:
    return datetime.now(UTC)
