"""Internal schemas the model fills in the map step (the report schema is public)."""

from pydantic import BaseModel, Field


class PageNotes(BaseModel):
    source_id: str = Field(description="The page's source id, e.g. 'S3'.")
    topic: str = Field(description="What the page is about, in a few words.")
    facts: list[str] = Field(description="Short factual notes with every useful specific.")


class PageNotesBatch(BaseModel):
    notes: list[PageNotes]
