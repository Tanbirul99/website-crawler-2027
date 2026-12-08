"""Application settings.

Every tunable value lives here and is read from environment variables
prefixed with ``WC_`` (or from ``api/.env`` during local development).
Nested values use a double underscore, e.g. ``WC_CRAWL__MAX_PAGES_LIMIT=20``.
"""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__

REPO_URL = "https://github.com/Tanbirul99/website-crawler-2027"
USER_AGENT_TOKEN = "WebsiteCrawler2027"  # noqa: S105 - a bot name, not a secret


class ScoreWeights(BaseModel):
    """Weights of the frontier priority formula (see docs/ARCHITECTURE.md §4.1)."""

    keyword: float = 0.6
    inlinks: float = 0.3
    sitemap: float = 0.2
    low_value: float = 0.5
    locale: float = 0.3
    # Subtracted once per page already picked from the same section (capped).
    diversity: float = 0.2


class ExtractConfig(BaseModel):
    """Main-content extraction and the Jina Reader fallback (ARCHITECTURE §4.2)."""

    # Below this many words, retry trafilatura in recall mode and keep the longer text.
    recall_min_words: int = 50
    # A page is a JS shell when its extracted text is shorter than this ...
    js_shell_max_chars: int = 200
    # ... and it has an empty app mount node or inline scripts are this share of the HTML.
    js_shell_script_ratio: float = 0.7

    jina_enabled: bool = True
    jina_base_url: str = "https://r.jina.ai/"
    jina_max_calls: int = 5
    jina_timeout_s: float = 20.0
    jina_max_bytes: int = 2 * 1024 * 1024


class ChunkConfig(BaseModel):
    """Heading-aware chunking; token counts are estimates (characters / 4)."""

    target_tokens: int = 500
    min_tokens: int = 100
    max_tokens: int = 700
    overlap_tokens: int = 50
    # Larger blocks (paragraph, code block, table) are split before packing.
    max_block_tokens: int = 400


class CrawlConfig(BaseModel):
    """Limits and politeness rules for one crawl."""

    max_pages_default: int = 15
    max_pages_limit: int = 25
    max_depth_default: int = 3
    max_depth_limit: int = 3
    concurrency: int = 4
    time_budget_s: float = 90.0
    # Stop after this many fetch attempts per accepted-page slot (non-HTML, errors, ...).
    max_fetch_factor: int = 3

    min_delay_s: float = 0.25
    max_crawl_delay_s: float = 2.0
    request_timeout_s: float = 10.0
    max_body_bytes: int = 2 * 1024 * 1024
    max_redirects: int = 5

    robots_max_bytes: int = 512 * 1024
    sitemap_max_bytes: int = 5 * 1024 * 1024
    sitemap_url_cap: int = 500
    sitemap_max_files: int = 5

    # Pages with fewer words only get exact-duplicate checks (SimHash is unreliable).
    simhash_min_words: int = 50
    # Random texts differ in ~32 of 64 bits; <= 6 still means "almost the same text".
    simhash_max_distance: int = 6

    user_agent: str = f"{USER_AGENT_TOKEN}/{__version__} (+{REPO_URL})"
    weights: ScoreWeights = ScoreWeights()
    extract: ExtractConfig = ExtractConfig()


class JobsConfig(BaseModel):
    """Job API limits (ARCHITECTURE §6). Jobs live in memory only (ADR-004)."""

    ttl_minutes: int = 60
    max_jobs: int = 50
    max_concurrent: int = 2
    # Whole job (crawl + KB + report); the crawl itself stops at CrawlConfig.time_budget_s.
    budget_s: float = 150.0
    daily_jobs_server_key: int = 5
    daily_jobs_byok: int = 20
    # Render puts the client address first in X-Forwarded-For. Off by default so a
    # local or directly exposed server cannot be fooled by a forged header.
    trust_forwarded_for: bool = False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WC_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"

    # Exact origins allowed to call the API from a browser.
    # Set as JSON in the environment, e.g. WC_CORS_ORIGINS='["https://example.vercel.app"]'
    cors_origins: list[str] = ["http://localhost:3000"]

    # Optional regex for extra origins, e.g. Vercel preview deployments:
    # WC_CORS_ORIGIN_REGEX='https://website-crawler-2027-.*\.vercel\.app'
    cors_origin_regex: str | None = None

    crawl: CrawlConfig = CrawlConfig()
    chunk: ChunkConfig = ChunkConfig()
    jobs: JobsConfig = JobsConfig()


@lru_cache
def get_settings() -> Settings:
    return Settings()
