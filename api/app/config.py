"""Application settings.

Every tunable value lives here and is read from environment variables
prefixed with ``WC_`` (or from ``api/.env`` during local development).
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WC_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"

    # Exact origins allowed to call the API from a browser.
    # Set as JSON in the environment, e.g. WC_CORS_ORIGINS='["https://example.vercel.app"]'
    cors_origins: list[str] = ["http://localhost:3000"]

    # Optional regex for extra origins, e.g. Vercel preview deployments:
    # WC_CORS_ORIGIN_REGEX='https://website-crawler-2027-.*\.vercel\.app'
    cors_origin_regex: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
