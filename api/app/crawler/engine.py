"""Crawl orchestration: robots → sitemaps → prioritized, polite, deduplicated fetching.

Each fetched page is extracted right away (trafilatura, with the Jina Reader
fallback for JavaScript shells), so duplicate detection works on the main
content rather than on navigation and footers.
"""

import asyncio
import re
import time
from collections import deque
from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from app.config import CrawlConfig
from app.crawler.dedupe import DuplicateDetector
from app.crawler.fetcher import Fetcher, FetchError, FetchResult
from app.crawler.frontier import Frontier, FrontierEntry, locale_of
from app.crawler.html import ParsedPage, parse_html
from app.crawler.models import (
    CrawlProgress,
    CrawlResult,
    CrawlStats,
    FetchedPage,
    SkipRecord,
)
from app.crawler.normalize import in_scope, normalize_url, path_depth, skip_reason
from app.crawler.robots import RobotsPolicy
from app.crawler.sitemap import SitemapError, parse_sitemap
from app.extract.content import ExtractedContent, content_from_markdown, extract_content
from app.extract.jina import JinaError, JinaReader
from app.extract.jsdetect import is_js_shell
from app.security.ssrf import Resolver, UrlRejectedError, system_resolver

ProgressCallback = Callable[[CrawlProgress], None]

_MARKDOWN_LINK_RE = re.compile(r"\[[^\]]*\]\((https?://[^)\s]+)\)")


@dataclass
class _Processed:
    """A fetched page after link parsing and (unless skipped) extraction."""

    result: FetchResult
    parsed: ParsedPage
    content: ExtractedContent | None
    js_shell: bool = False


class CrawlError(Exception):
    """The crawl could not start. ``code`` is part of the public API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


async def crawl(
    url: str,
    config: CrawlConfig,
    *,
    max_pages: int | None = None,
    max_depth: int | None = None,
    resolver: Resolver = system_resolver,
    on_progress: ProgressCallback | None = None,
) -> CrawlResult:
    """Crawl one website and return its most important pages, already extracted."""
    async with AsyncExitStack() as stack:
        fetcher = await stack.enter_async_context(Fetcher(config, resolver))
        jina = None
        if config.extract.jina_enabled:
            jina = await stack.enter_async_context(JinaReader(config.extract, config.user_agent))
        run = _CrawlRun(config, fetcher, max_pages, max_depth, on_progress, jina)
        return await run.execute(url)


class _CrawlRun:
    def __init__(
        self,
        config: CrawlConfig,
        fetcher: Fetcher,
        max_pages: int | None,
        max_depth: int | None,
        on_progress: ProgressCallback | None,
        jina: JinaReader | None = None,
    ) -> None:
        self.config = config
        self.fetcher = fetcher
        self.jina = jina
        self.max_pages = _clamp(max_pages or config.max_pages_default, 1, config.max_pages_limit)
        self.max_depth = _clamp(
            config.max_depth_default if max_depth is None else max_depth, 0, config.max_depth_limit
        )
        self.on_progress = on_progress
        self.pages: list[FetchedPage] = []
        self.skipped: list[SkipRecord] = []
        self.warnings: list[str] = []
        self.stats = CrawlStats()
        self.detector = DuplicateDetector(config.simhash_min_words, config.simhash_max_distance)
        self.fetched_urls: set[str] = set()
        self.discovered: set[str] = set()
        self.ranks: dict[str, int] = {}
        self.js_skipped = 0

    async def execute(self, url: str) -> CrawlResult:
        started = time.perf_counter()
        start = normalize_url(url)
        if start is None:
            raise CrawlError("invalid_url", "Please enter a valid http(s) website address.")
        try:
            await self.fetcher.validate(start)
        except UrlRejectedError as exc:
            raise CrawlError(exc.code, exc.message) from exc

        host = urlsplit(start).hostname or ""
        robots = await self._load_robots(start)
        if not robots.can_fetch(start):
            raise CrawlError(
                "robots_disallowed", "This website's robots.txt does not allow crawling."
            )

        frontier = Frontier(self.config.weights, home_locale=locale_of(start))
        frontier.add(start, 0, from_link=False)
        await self._seed_from_sitemaps(start, host, robots, frontier)

        await self._crawl_loop(frontier, robots, host, start)

        if self.js_skipped:
            self.warnings.append(
                f"{self.js_skipped} page(s) need JavaScript to show their text and were skipped."
            )
        self.stats.pages_accepted = len(self.pages)
        self.stats.pages_skipped = len(self.skipped)
        self.stats.duration_ms = int((time.perf_counter() - started) * 1000)
        return CrawlResult(
            start_url=start,
            site_host=host,
            pages=self.pages,
            skipped=self.skipped,
            warnings=self.warnings,
            stats=self.stats,
        )

    # --- setup -------------------------------------------------------------

    async def _load_robots(self, start: str) -> RobotsPolicy:
        robots_url = urljoin(start, "/robots.txt")
        try:
            result = await self.fetcher.fetch(
                robots_url, max_bytes=self.config.robots_max_bytes, html_only=False
            )
            policy = RobotsPolicy.from_text(result.text())
        except FetchError as exc:
            if exc.status_code is not None and 400 <= exc.status_code < 500:
                policy = RobotsPolicy.missing()
            else:
                policy = RobotsPolicy.unavailable()
        self.stats.robots = policy.status
        delay = policy.crawl_delay()
        if delay:
            self.fetcher.set_crawl_delay(delay)
            self.stats.crawl_delay_s = min(delay, self.config.max_crawl_delay_s)
        return policy

    async def _seed_from_sitemaps(
        self, start: str, host: str, robots: RobotsPolicy, frontier: Frontier
    ) -> None:
        queue = deque(robots.sitemaps() or [urljoin(start, "/sitemap.xml")])
        visited: set[str] = set()
        while queue and len(visited) < self.config.sitemap_max_files:
            sitemap_url = normalize_url(queue.popleft())
            if sitemap_url is None or sitemap_url in visited:
                continue
            visited.add(sitemap_url)
            try:
                result = await self.fetcher.fetch(
                    sitemap_url, max_bytes=self.config.sitemap_max_bytes, html_only=False
                )
                parsed = parse_sitemap(
                    result.body, self.config.sitemap_max_bytes, self.config.sitemap_url_cap
                )
            except FetchError as exc:
                if exc.status_code != 404:
                    self.warnings.append(f"Sitemap {sitemap_url} skipped: {exc.reason}")
                continue
            except SitemapError as exc:
                self.warnings.append(f"Sitemap {sitemap_url} skipped: {exc}")
                continue
            queue.extend(parsed.child_sitemaps)
            for entry in parsed.pages:
                if self.stats.sitemap_urls >= self.config.sitemap_url_cap:
                    return
                page_url = normalize_url(entry.url)
                if page_url is None or not in_scope(page_url, host) or skip_reason(page_url):
                    continue
                depth = path_depth(page_url)
                if depth <= self.max_depth:
                    frontier.add(page_url, depth, from_link=False, sitemap_priority=entry.priority)
                    self.stats.sitemap_urls += 1

    # --- main loop ---------------------------------------------------------

    async def _crawl_loop(
        self, frontier: Frontier, robots: RobotsPolicy, host: str, start: str
    ) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.config.time_budget_s
        max_fetches = self.max_pages * self.config.max_fetch_factor
        pending: dict[asyncio.Task[_Processed | FetchError], FrontierEntry] = {}
        rank = 0
        timed_out = False
        start_handled = False

        try:
            while True:
                # The start page goes first and alone: its links (inlink counts)
                # shape the priorities of everything after it.
                concurrency = self.config.concurrency if start_handled else 1
                while (
                    frontier
                    and len(pending) < concurrency
                    and len(self.pages) + len(pending) < self.max_pages
                    and self.stats.fetch_attempts < max_fetches
                ):
                    entry = (frontier.take(start) if rank == 0 else None) or frontier.pop()
                    if entry is None:
                        break
                    if not robots.can_fetch(entry.url):
                        self._skip(entry.url, "robots_disallowed")
                        continue
                    rank += 1
                    self.ranks[entry.url] = rank
                    self.stats.fetch_attempts += 1
                    task = asyncio.create_task(self._process(entry.url, host))
                    pending[task] = entry

                if not pending:
                    break
                remaining = deadline - loop.time()
                if remaining <= 0:
                    timed_out = True
                    break
                done, _ = await asyncio.wait(
                    pending, timeout=remaining, return_when=asyncio.FIRST_COMPLETED
                )
                for task in done:
                    entry = pending.pop(task)
                    self._handle(entry, task.result(), frontier, host)
                    start_handled = True
                    if self.on_progress is not None:
                        self.on_progress(
                            CrawlProgress(
                                pages_done=len(self.pages),
                                pages_queued=len(frontier),
                                current_url=entry.url,
                            )
                        )
        finally:
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

        if timed_out:
            self.stats.stopped_reason = "time_budget"
            self.warnings.append("Crawl stopped early: time budget reached.")
        elif len(self.pages) >= self.max_pages:
            self.stats.stopped_reason = "max_pages"
        elif self.stats.fetch_attempts >= max_fetches and frontier:
            self.stats.stopped_reason = "max_fetches"
            self.warnings.append("Crawl stopped early: too many pages could not be used.")

    async def _process(self, url: str, host: str) -> _Processed | FetchError:
        try:
            result = await self.fetcher.fetch(url, scope_host=host)
            html = result.text()
            parsed = parse_html(html)
            if parsed.noindex or result.final_url in self.fetched_urls:
                return _Processed(result, parsed, None)
            extract_config = self.config.extract
            content = await asyncio.to_thread(
                extract_content, html, result.final_url, extract_config
            )
            if not is_js_shell(html, content.text, extract_config):
                return _Processed(result, parsed, content)
            self.stats.js_shells += 1
            content = await self._jina_fallback(result.final_url, content)
            return _Processed(result, parsed, content, js_shell=True)
        except FetchError as exc:
            return exc
        except Exception as exc:  # noqa: BLE001 - one bad page must never end the crawl
            return FetchError("fetch_error", type(exc).__name__)

    async def _jina_fallback(self, url: str, content: ExtractedContent) -> ExtractedContent:
        if self.jina is None or not self.jina.reserve():
            return content
        try:
            page = await self.jina.read(url)
        except JinaError as exc:
            self.warnings.append(f"Jina Reader failed for {url}: {exc}")
            return content
        self.stats.jina_calls += 1
        if len(page.markdown) <= len(content.markdown):
            return content
        metadata = content.metadata
        if not metadata.title and page.title:
            metadata = metadata.model_copy(update={"title": page.title})
        return content_from_markdown(page.markdown, metadata, "jina")

    def _handle(
        self,
        entry: FrontierEntry,
        outcome: _Processed | FetchError,
        frontier: Frontier,
        host: str,
    ) -> None:
        if isinstance(outcome, FetchError):
            self._skip(entry.url, outcome.reason, outcome.detail)  # type: ignore[arg-type]
            return

        result = outcome.result
        final = result.final_url
        if final in self.fetched_urls:
            self._skip(entry.url, "duplicate", f"redirects to {final}")
            self.stats.duplicates += 1
            return
        self.fetched_urls.add(final)
        frontier.mark_done(final)

        parsed = outcome.parsed
        content = outcome.content
        if not parsed.nofollow and entry.depth < self.max_depth:
            base = urljoin(final, parsed.base_href) if parsed.base_href else final
            links = list(parsed.links)
            if content is not None and content.method == "jina":
                # A JavaScript shell has no <a> tags; the rendered Markdown does.
                links += [(href, False) for href in _MARKDOWN_LINK_RE.findall(content.markdown)]
            for href, nofollow in links:
                if nofollow:
                    continue
                link = normalize_url(href, base=base)
                if link is None:
                    continue
                if not in_scope(link, host):
                    self.stats.external_links += 1
                    continue
                if skip_reason(link):
                    continue
                if link not in self.discovered:
                    self.discovered.add(link)
                    self.stats.links_discovered += 1
                frontier.add(link, entry.depth + 1)

        if parsed.noindex:
            self._skip(entry.url, "noindex")
            return
        if content is None:  # only when another task already fetched the same final URL
            self._skip(entry.url, "duplicate", f"same page as {final}")
            self.stats.duplicates += 1
            return
        if outcome.js_shell and content.method != "jina":
            # Without a rendered version the text is only "please enable JavaScript".
            self.js_skipped += 1
            self._skip(entry.url, "no_content", "needs JavaScript to show its text")
            return
        if content.word_count == 0:
            self._skip(entry.url, "no_content", "no readable text found")
            return

        fingerprint = self.detector.fingerprint(content.text)
        match = self.detector.check(fingerprint)
        if match is not None:
            self._skip(entry.url, "duplicate", f"{match.kind} duplicate of {match.original_url}")
            self.stats.duplicates += 1
            return
        self.detector.add(final, fingerprint)

        self.pages.append(
            FetchedPage(
                rank=self.ranks[entry.url],
                url=entry.url,
                final_url=final,
                depth=entry.depth,
                score=round(entry.score, 4),
                status_code=result.status_code,
                title=content.metadata.title or parsed.title,
                text=content.text,
                markdown=content.markdown,
                metadata=content.metadata,
                extraction=content.method,
                js_shell=outcome.js_shell,
                word_count=content.word_count,
                content_hash=fingerprint.content_hash,
                links_found=len(parsed.links),
                fetched_at=datetime.now(UTC),
                elapsed_ms=result.elapsed_ms,
            )
        )

    def _skip(self, url: str, reason: str, detail: str = "") -> None:
        self.skipped.append(SkipRecord(url=url, reason=reason, detail=detail))  # type: ignore[arg-type]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))
