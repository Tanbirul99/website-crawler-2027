"""Run one job: crawl (with extraction) → build the KB → report (Phase 5).

States follow ARCHITECTURE §4. Extraction happens inside the crawl, so there
is no separate ``extracting`` state. Until the report engine exists, a job
that asks for a report ends as ``completed_partial``: the KB is ready, the
report is not.
"""

import asyncio
import logging
from datetime import UTC, datetime

from app.config import Settings
from app.crawler.engine import CrawlError, crawl
from app.extract.kb import build_kb
from app.jobs.store import Job
from app.security.ssrf import Resolver, system_resolver

logger = logging.getLogger("app.jobs")

REPORT_UNAVAILABLE = (
    "The plain-language report is not available yet; the developer knowledge base is ready."
)


class Pipeline:
    def __init__(self, settings: Settings, *, resolver: Resolver = system_resolver) -> None:
        self.settings = settings
        self.resolver = resolver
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
            async with asyncio.timeout(self.settings.jobs.budget_s):
                await self._stages(job)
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
            logger.info(
                "job finished",
                extra={
                    **log,
                    "state": job.state,
                    "code": job.error.code if job.error else None,
                    "pages": job.progress.pages_done,
                    "timings": {t.stage: t.duration_ms for t in job.timings},
                },
            )

    async def _stages(self, job: Job) -> None:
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
            job.warnings.append(REPORT_UNAVAILABLE)
        job.finish("completed_partial", _now())


def _now() -> datetime:
    return datetime.now(UTC)
