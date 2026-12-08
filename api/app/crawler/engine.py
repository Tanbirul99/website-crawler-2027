"""Crawl orchestration: robots → sitemaps → prioritized, polite, deduplicated fetching."""

import asyncio
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from app.config import CrawlConfig
from app.crawler.dedupe import DuplicateDetector
from app.crawler.fetcher import Fetcher, FetchError, FetchResult
from app.crawler.frontier import Frontier, FrontierEntry, locale_of
from app.crawler.html import parse_html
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
from app.security.ssrf import Resolver, UrlRejectedError, system_resolver

ProgressCallback = Callable[[CrawlProgress], None]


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
    """Crawl one website and return its most important pages."""
    async with Fetcher(config, resolver) as fetcher:
        run = _CrawlRun(config, fetcher, max_pages, max_depth, on_progress)
        return await run.execute(url)


class _CrawlRun:
    def __init__(
        self,
        config: CrawlConfig,
        fetcher: Fetcher,
        max_pages: int | None,
        max_depth: int | None,
        on_progress: ProgressCallback | None,
    ) -> None:
        self.config = config
        self.fetcher = fetcher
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
        pending: dict[asyncio.Task[FetchResult | FetchError], FrontierEntry] = {}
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
                    task = asyncio.create_task(self._fetch(entry.url, host))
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

    async def _fetch(self, url: str, host: str) -> FetchResult | FetchError:
        try:
            return await self.fetcher.fetch(url, scope_host=host)
        except FetchError as exc:
            return exc
        except Exception as exc:  # noqa: BLE001 - one bad page must never end the crawl
            return FetchError("fetch_error", type(exc).__name__)

    def _handle(
        self,
        entry: FrontierEntry,
        outcome: FetchResult | FetchError,
        frontier: Frontier,
        host: str,
    ) -> None:
        if isinstance(outcome, FetchError):
            self._skip(entry.url, outcome.reason, outcome.detail)  # type: ignore[arg-type]
            return

        final = outcome.final_url
        if final in self.fetched_urls:
            self._skip(entry.url, "duplicate", f"redirects to {final}")
            self.stats.duplicates += 1
            return
        self.fetched_urls.add(final)
        frontier.mark_done(final)

        parsed = parse_html(outcome.text())
        if not parsed.nofollow and entry.depth < self.max_depth:
            base = urljoin(final, parsed.base_href) if parsed.base_href else final
            for href, nofollow in parsed.links:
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

        fingerprint = self.detector.fingerprint(parsed.text)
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
                status_code=outcome.status_code,
                title=parsed.title,
                text=parsed.text,
                html=outcome.text(),
                word_count=fingerprint.word_count,
                content_hash=fingerprint.content_hash,
                links_found=len(parsed.links),
                fetched_at=datetime.now(UTC),
                elapsed_ms=outcome.elapsed_ms,
            )
        )

    def _skip(self, url: str, reason: str, detail: str = "") -> None:
        self.skipped.append(SkipRecord(url=url, reason=reason, detail=detail))  # type: ignore[arg-type]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))
