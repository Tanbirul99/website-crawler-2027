"""Data produced by a crawl."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SkipReasonCode = Literal[
    "robots_disallowed",
    "blocked_url",
    "unresolvable_host",
    "invalid_url",
    "http_error",
    "fetch_error",
    "timeout",
    "non_html",
    "too_large",
    "too_many_redirects",
    "out_of_scope_redirect",
    "duplicate",
    "noindex",
]

StopReason = Literal["completed", "max_pages", "max_fetches", "time_budget"]


class FetchedPage(BaseModel):
    rank: int = Field(description="Order in which the frontier chose this page (1 = first).")
    url: str
    final_url: str
    depth: int
    score: float
    status_code: int
    title: str
    text: str
    html: str = Field(repr=False)
    word_count: int
    content_hash: str
    links_found: int
    fetched_at: datetime
    elapsed_ms: int


class SkipRecord(BaseModel):
    url: str
    reason: SkipReasonCode
    detail: str = ""


class CrawlStats(BaseModel):
    fetch_attempts: int = 0
    pages_accepted: int = 0
    pages_skipped: int = 0
    duplicates: int = 0
    sitemap_urls: int = 0
    links_discovered: int = 0
    external_links: int = 0
    robots: str = "missing"
    crawl_delay_s: float | None = None
    stopped_reason: StopReason = "completed"
    duration_ms: int = 0


class CrawlResult(BaseModel):
    start_url: str
    site_host: str
    pages: list[FetchedPage]
    skipped: list[SkipRecord]
    warnings: list[str]
    stats: CrawlStats


class CrawlProgress(BaseModel):
    pages_done: int
    pages_queued: int
    current_url: str
