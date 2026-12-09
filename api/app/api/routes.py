"""HTTP endpoints (ARCHITECTURE §5)."""

from typing import Annotated

from fastapi import APIRouter, Header, Request, Response

from app import __version__
from app.crawler.normalize import normalize_url
from app.jobs.store import ApiError
from app.models import (
    FINISHED_STATES,
    ErrorResponse,
    HealthResponse,
    JobCreated,
    JobRequest,
    JobResult,
    JobStatus,
    LimitsResponse,
    QuotaBucket,
)
from app.security.ratelimit import client_ip
from app.security.ssrf import UrlRejectedError, check_url_syntax
from app.summarize.factory import ByokKey

router = APIRouter()

PROVIDERS = {"claude", "gemini", "groq"}


def _errors(*codes: int) -> dict[int | str, dict[str, object]]:
    return {code: {"model": ErrorResponse} for code in codes}


@router.get("/health", tags=["system"])
async def health() -> HealthResponse:
    """Liveness check. The web app also calls it on page load to wake the API."""
    return HealthResponse(status="ok", version=__version__)


def validate_url(raw: str) -> str:
    """Normalize and check the URL without any network access."""
    candidate = raw.strip()
    if not candidate or any(ch.isspace() for ch in candidate):
        raise ApiError(400, "invalid_url", "Please enter a valid http(s) website address.")
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    try:
        check_url_syntax(candidate)
    except UrlRejectedError as exc:
        raise ApiError(400, exc.code, exc.message) from exc
    url = normalize_url(candidate)
    if url is None:
        raise ApiError(400, "invalid_url", "Please enter a valid http(s) website address.")
    return url


@router.post(
    "/api/jobs",
    status_code=202,
    tags=["jobs"],
    responses=_errors(400, 429, 503),
)
async def create_job(
    body: JobRequest,
    request: Request,
    response: Response,
    x_llm_provider: Annotated[str | None, Header(description="claude, gemini or groq")] = None,
    x_llm_key: Annotated[str | None, Header(description="Your own LLM API key (BYOK)")] = None,
) -> JobCreated:
    """Start crawling a website. Poll the status URL until the job is finished."""
    url = validate_url(body.url)
    byok = bool(x_llm_key)
    if byok and (x_llm_provider or "").lower() not in PROVIDERS:
        raise ApiError(400, "invalid_request", "X-LLM-Provider must be claude, gemini or groq.")

    state = request.app.state
    limiter = state.limiter
    jobs_cfg = state.settings.jobs
    client = client_ip(request, jobs_cfg.trust_forwarded_for, jobs_cfg.forwarded_hops)
    bucket = "server_key" if body.generate_report and not byok else "byok"
    if limiter.remaining(client, bucket) <= 0:
        raise ApiError(
            429,
            "rate_limited",
            "You have used today's free jobs from this network. Try again tomorrow"
            + (" or use your own LLM key." if bucket == "server_key" else "."),
            {"Retry-After": str(limiter.retry_after_s())},
        )

    job = state.store.create(body, url)
    if byok and body.generate_report:
        job.byok = ByokKey((x_llm_provider or "").lower(), x_llm_key or "")
    limiter.hit(client, bucket)
    state.pipeline.start(job)
    response.headers["Location"] = f"/api/jobs/{job.id}"
    return JobCreated(
        job_id=job.id,
        state=job.state,
        status_url=f"/api/jobs/{job.id}",
        result_url=f"/api/jobs/{job.id}/result",
    )


@router.get("/api/jobs/{job_id}", tags=["jobs"], responses=_errors(404))
async def job_status(job_id: str, request: Request) -> JobStatus:
    """Status, progress, stage timings and warnings of a job."""
    return request.app.state.store.get(job_id).status()


@router.get("/api/jobs/{job_id}/result", tags=["jobs"], responses=_errors(404, 409))
async def job_result(job_id: str, request: Request) -> JobResult:
    """The Developer Knowledge Base and the plain-language report of a finished job."""
    job = request.app.state.store.get(job_id)
    if job.state not in FINISHED_STATES:
        raise ApiError(409, "job_not_ready", "This job is still running.")
    if job.kb is None:
        message = job.error.message if job.error else "This job produced no result."
        raise ApiError(409, "job_failed", message)
    return JobResult(job_id=job.id, state=job.state, kb=job.kb, report=job.report)


@router.get("/api/limits", tags=["system"])
async def limits(request: Request) -> LimitsResponse:
    """Today's remaining jobs for your network, and the server's limits."""
    state = request.app.state
    settings = state.settings
    limiter = state.limiter
    client = client_ip(request, settings.jobs.trust_forwarded_for, settings.jobs.forwarded_hops)

    def bucket(name: str) -> QuotaBucket:
        used = limiter.used(client, name)
        limit = limiter.limits[name]
        return QuotaBucket(limit=limit, used=used, remaining=max(limit - used, 0))

    return LimitsResponse(
        server_key=bucket("server_key"),
        byok=bucket("byok"),
        resets_at=limiter.resets_at(),
        max_pages_default=settings.crawl.max_pages_default,
        max_pages_limit=settings.crawl.max_pages_limit,
        max_depth_limit=settings.crawl.max_depth_limit,
        max_concurrent_jobs=settings.jobs.max_concurrent,
        job_ttl_minutes=settings.jobs.ttl_minutes,
    )


# TEMPORARY (remove after measuring Render's proxy chain, ADR-019): shows the caller
# only the forwarding headers of their own request.
@router.get("/api/_probe/forwarded", include_in_schema=False)
async def probe_forwarded(request: Request) -> dict[str, str | None]:
    names = ["x-forwarded-for", "cf-connecting-ip", "true-client-ip", "x-real-ip", "forwarded"]
    out: dict[str, str | None] = {n: request.headers.get(n) for n in names}
    out["peer"] = request.client.host if request.client else None
    return out
