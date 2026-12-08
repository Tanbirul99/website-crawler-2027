"""Public data models (the API contract)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(description="Always 'ok' when the service is running.")
    version: str = Field(description="API version.", examples=["0.1.0"])


# --- Developer Knowledge Base (Phase 3) ---------------------------------------


class SiteInfo(BaseModel):
    start_url: str
    host: str
    title: str = Field(description="Site name, from og:site_name or the home page title.")
    description: str
    lang: str | None = None


class ExtractedPage(BaseModel):
    page_id: str = Field(description="Stable id; also the file name pages/<page_id>.md.")
    url: str = Field(description="URL as discovered by the crawler.")
    final_url: str = Field(description="URL after redirects; the page's content lives here.")
    title: str
    description: str = Field(description="Meta description, or the first sentence of the text.")
    lang: str | None = None
    canonical: str | None = None
    published: str | None = None
    modified: str | None = None
    rank: int
    depth: int
    word_count: int
    extraction: Literal["trafilatura", "recall", "fallback", "jina"]
    fetched_at: datetime
    markdown: str


class Chunk(BaseModel):
    chunk_id: str = Field(examples=["pricing#2"])
    page_id: str
    index: int = Field(description="Position of the chunk within its page, from 0.")
    url: str
    title: str
    heading_path: list[str] = Field(examples=[["Pricing", "Team plan"]])
    text: str
    tokens: int = Field(description="Estimated tokens (characters / 4).")


class DeveloperKB(BaseModel):
    site: SiteInfo
    generated_at: datetime
    pages: list[ExtractedPage]
    chunks: list[Chunk]
    llms_txt: str
    llms_full_txt: str
    manifest: dict[str, Any]
    sitemap_tree: dict[str, Any]


# --- Job API (Phase 4) ------------------------------------------------------------

JobState = Literal[
    "queued", "crawling", "building_kb", "summarizing", "completed", "completed_partial", "failed"
]
FINISHED_STATES: frozenset[str] = frozenset({"completed", "completed_partial", "failed"})


class JobRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"url": "https://fastapi.tiangolo.com/", "max_pages": 15, "language": "en"}
            ]
        },
    )

    url: str = Field(min_length=4, max_length=2048, description="Website address (http or https).")
    max_pages: int = Field(default=15, ge=1, le=25, description="Pages to crawl, at most 25.")
    max_depth: int = Field(default=3, ge=0, le=3, description="Link depth from the start page.")
    language: Literal["en", "bn"] = Field(default="en", description="Language of the report.")
    length_tier: Literal["auto", "brief", "standard", "extended"] = "auto"
    generate_report: bool = Field(
        default=True, description="Also write the plain-language report (needs an LLM)."
    )


class JobCreated(BaseModel):
    job_id: str
    state: JobState
    status_url: str
    result_url: str


class ErrorDetail(BaseModel):
    code: str = Field(examples=["invalid_url"])
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class JobProgress(BaseModel):
    pages_done: int = 0
    pages_total_estimate: int = 0
    pages_queued: int = 0
    current_url: str | None = None


class StageTiming(BaseModel):
    stage: str
    duration_ms: int


class JobStatus(BaseModel):
    id: str
    state: JobState
    url: str
    created_at: datetime
    finished_at: datetime | None = None
    expires_at: datetime
    progress: JobProgress
    timings: list[StageTiming] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: ErrorDetail | None = None
    result_ready: bool = False


class JobResult(BaseModel):
    job_id: str
    state: JobState
    kb: DeveloperKB
    report: None = Field(default=None, description="The plain-language report (Phase 5).")


class QuotaBucket(BaseModel):
    limit: int
    used: int
    remaining: int


class LimitsResponse(BaseModel):
    server_key: QuotaBucket = Field(description="Jobs with a report on the server's free LLM key.")
    byok: QuotaBucket = Field(description="Jobs with your own LLM key, or without a report.")
    resets_at: datetime
    max_pages_default: int
    max_pages_limit: int
    max_depth_limit: int
    max_concurrent_jobs: int
    job_ttl_minutes: int
