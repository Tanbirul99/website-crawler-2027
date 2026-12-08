"""Public data models (the API contract)."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(description="Always 'ok' when the service is running.")
    version: str = Field(description="API version.", examples=["0.1.0"])
