"""FastAPI application factory.

Run locally with ``uv run fastapi dev app/main.py``.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routes import router
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(
        title="Website Crawler 2027 API",
        version=__version__,
        description=(
            "Crawl a website and turn it into a developer knowledge base "
            "and a plain-language, citation-backed report."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-LLM-Provider", "X-LLM-Key"],
    )

    app.include_router(router)
    return app


app = create_app()
