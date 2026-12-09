"""Application settings.

Every tunable value lives here and is read from environment variables
prefixed with ``WC_`` (or from ``api/.env`` during local development).
Nested values use a double underscore, e.g. ``WC_CRAWL__MAX_PAGES_LIMIT=20``.
"""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator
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
    # Behind a proxy, read the client from X-Forwarded-For. Off by default so a
    # local or directly exposed server cannot be fooled by a forged header.
    trust_forwarded_for: bool = False
    # Entries the trusted proxies append, counted from the right. The client controls
    # everything to the left, so the leftmost entry must never be trusted (ADR-019).
    forwarded_hops: int = Field(default=1, ge=1, le=5)


class LLMConfig(BaseModel):
    """Report engine (ARCHITECTURE §4.3, ADR-005/006/017).

    Server keys come from the environment only, e.g. ``WC_LLM__GEMINI_API_KEY``.
    Token budgets are estimates (characters / 4).
    """

    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None

    @field_validator("gemini_api_key", "groq_api_key", mode="before")
    @classmethod
    def _blank_is_missing(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = "gemini-3.5-flash-lite"
    # A second free model with its own quota and capacity, tried when the first is
    # overloaded (503 "high demand") or out of quota. Empty to disable.
    gemini_fallback_model: str | None = "gemini-3.1-flash-lite"
    gemini_context_tokens: int = 100_000
    gemini_job_tokens: int = 40_000
    gemini_max_output_tokens: int = 16_000

    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    # The free tier allows only a few thousand tokens per minute, so Groq gets
    # one small single-pass call with shorter page excerpts.
    groq_context_tokens: int = 4_000
    groq_job_tokens: int = 4_000
    groq_max_output_tokens: int = 6_000
    groq_reasoning_effort: str | None = "low"

    claude_base_url: str = "https://api.anthropic.com/v1"
    claude_api_version: str = "2026-10-21"
    claude_map_model: str = "claude-haiku-5-5"
    claude_reduce_model: str = "claude-opus-5-5"
    claude_context_tokens: int = 150_000
    claude_job_tokens: int = 40_000
    claude_max_output_tokens: int = 16_000

    # A report call takes 10-30 s; a slower one is treated as overloaded (next provider).
    timeout_s: float = 40.0
    temperature: float = 0.2
    # Transient errors (5xx, timeouts, invalid output) are retried this often per provider.
    retries: int = 2
    backoff_s: float = 3.0
    map_concurrency: int = 2

    # Budget and strategy.
    page_cap_tokens: int = 1_500
    page_min_tokens: int = 300
    prompt_overhead_tokens: int = 1_500
    batch_min_pages: int = 3
    batch_max_pages: int = 5

    # Auto length tier from the words of the pages used.
    brief_max_words: int = 2_500
    standard_max_words: int = 9_000
    min_citation_coverage: float = 0.8
    reading_wpm: int = 200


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
    llm: LLMConfig = LLMConfig()


@lru_cache
def get_settings() -> Settings:
    return Settings()
