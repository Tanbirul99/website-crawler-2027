"""FastAPI application factory.

Run locally with ``uv run fastapi dev app/main.py``.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.routes import router
from app.config import Settings, get_settings
from app.jobs.pipeline import Pipeline, ProviderFactory
from app.jobs.store import ApiError, JobStore
from app.logs import configure_logging
from app.security.ratelimit import RateLimiter
from app.security.ssrf import Resolver, system_resolver

logger = logging.getLogger("app.api")


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None):
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status, headers=headers
    )


def create_app(
    settings: Settings | None = None,
    *,
    resolver: Resolver = system_resolver,
    providers: ProviderFactory | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await app.state.pipeline.shutdown()

    app = FastAPI(
        title="Website Crawler 2027 API",
        version=__version__,
        description=(
            "Crawl a website and turn it into a developer knowledge base "
            "and a plain-language, citation-backed report."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.store = JobStore(settings.jobs)
    app.state.limiter = RateLimiter(
        {"server_key": settings.jobs.daily_jobs_server_key, "byok": settings.jobs.daily_jobs_byok}
    )
    app.state.pipeline = (
        Pipeline(settings, resolver=resolver)
        if providers is None
        else Pipeline(settings, resolver=resolver, providers=providers)
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-LLM-Provider", "X-LLM-Key"],
        expose_headers=["Retry-After", "Location"],
    )

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(part) for part in first.get("loc", ())[1:]) or "request"
        return _error(400, "invalid_request", f"{field}: {first.get('msg', 'invalid value')}")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _error(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error")
        return _error(500, "internal_error", "Something went wrong on the server.")

    app.include_router(router)
    return app


app = create_app()
