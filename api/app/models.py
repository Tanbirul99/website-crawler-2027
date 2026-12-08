"""Public data models (the API contract)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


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
