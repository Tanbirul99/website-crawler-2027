"""Job store (TTL, cap, busy), pipeline edge cases, rate limiter, logging, OpenAPI export."""

import asyncio
import io
import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from starlette.requests import Request

from app import cli
from app.config import CrawlConfig, ExtractConfig, JobsConfig, Settings
from app.crawler.models import CrawlProgress
from app.jobs import pipeline as pipeline_module
from app.jobs.pipeline import Pipeline
from app.jobs.store import ApiError, Job, JobStore
from app.logs import JsonFormatter, RedactFilter, configure_logging, redact
from app.models import JobRequest
from app.security.ratelimit import RateLimiter, client_ip

REQUEST = JobRequest(url="https://shop.example/")


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def finished_job(store: JobStore):
    job = store.create(REQUEST, "https://shop.example/")
    job.finish("completed", datetime.now(UTC))
    return job


def test_finished_jobs_expire_after_the_ttl() -> None:
    clock = Clock()
    store = JobStore(JobsConfig(ttl_minutes=60), clock=clock)
    job = finished_job(store)
    running = store.create(REQUEST, "https://shop.example/")
    clock.t += 60 * 60 - 1
    assert store.get(job.id) is job
    clock.t += 2
    with pytest.raises(ApiError) as excinfo:
        store.get(job.id)
    assert (excinfo.value.status_code, excinfo.value.code) == (404, "job_expired")
    assert store.get(running.id) is running  # running jobs are never evicted
    with pytest.raises(ApiError) as excinfo:
        store.get("unknown")
    assert excinfo.value.code == "job_not_found"


def test_store_never_holds_more_than_the_cap() -> None:
    clock = Clock()
    store = JobStore(JobsConfig(max_jobs=50), clock=clock)
    ids = []
    for _ in range(120):
        clock.t += 1
        ids.append(finished_job(store).id)
    assert len(store) == 50
    with pytest.raises(ApiError) as excinfo:
        store.get(ids[0])
    assert excinfo.value.code == "job_expired"  # evicted oldest-first
    assert store.get(ids[-1])


def test_store_refuses_new_jobs_at_the_concurrency_cap() -> None:
    store = JobStore(JobsConfig(max_concurrent=2))
    store.create(REQUEST, "u")
    store.create(REQUEST, "u")
    with pytest.raises(ApiError) as excinfo:
        store.create(REQUEST, "u")
    assert (excinfo.value.status_code, excinfo.value.code) == (503, "server_busy")


def test_job_status_and_progress() -> None:
    store = JobStore(JobsConfig())
    job = store.create(
        JobRequest(url="https://shop.example/", max_pages=7), "https://shop.example/"
    )
    job.on_progress(
        CrawlProgress(pages_done=2, pages_queued=5, current_url="https://shop.example/a")
    )
    with job.stage("crawling"):
        pass
    status = job.status()
    assert status.progress.pages_total_estimate == 7 and status.progress.pages_done == 2
    assert status.timings[0].stage == "crawling" and not status.result_ready
    assert status.expires_at - status.created_at == timedelta(minutes=60)
    job.fail("x", "y", datetime.now(UTC))
    assert job.status().progress.current_url is None and job.finished


# --- pipeline edge cases -------------------------------------------------------------


def settings(**jobs) -> Settings:
    crawl = CrawlConfig(min_delay_s=0, extract=ExtractConfig(jina_enabled=False))
    return Settings(crawl=crawl, jobs=JobsConfig(**jobs))


async def slow_resolver(host: str, port: int) -> list[str]:
    await asyncio.sleep(10)
    return []


async def test_job_budget_stops_a_slow_job() -> None:
    store = JobStore(JobsConfig())
    job = store.create(REQUEST, "https://shop.example/")
    await Pipeline(settings(budget_s=0.05), resolver=slow_resolver).run(job)
    assert job.state == "failed" and job.error.code == "job_timeout"


async def test_unexpected_errors_fail_the_job(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken_crawl(*args, **kwargs):
        raise RuntimeError("bug")

    monkeypatch.setattr(pipeline_module, "crawl", broken_crawl)
    job = JobStore(JobsConfig()).create(REQUEST, "https://shop.example/")
    await Pipeline(settings()).run(job)
    assert job.error.code == "internal_error"


async def test_crawl_without_pages_fails_with_no_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.crawler.models import CrawlResult, CrawlStats

    async def empty_crawl(*args, **kwargs):
        return CrawlResult(
            start_url="https://shop.example/",
            site_host="shop.example",
            pages=[],
            skipped=[],
            warnings=["Crawl stopped early: time budget reached."],
            stats=CrawlStats(),
        )

    monkeypatch.setattr(pipeline_module, "crawl", empty_crawl)
    job = JobStore(JobsConfig()).create(REQUEST, "https://shop.example/")
    await Pipeline(settings()).run(job)
    assert job.error.code == "no_pages"
    assert job.warnings == ["Crawl stopped early: time budget reached."]


async def test_shutdown_cancels_running_jobs() -> None:
    pipeline = Pipeline(settings(), resolver=slow_resolver)
    job = JobStore(JobsConfig()).create(REQUEST, "https://shop.example/")
    pipeline.start(job)
    await asyncio.sleep(0.01)
    await pipeline.shutdown()
    assert job.state == "failed" and job.error.code == "server_restart"


# --- rate limiter --------------------------------------------------------------------


def test_rate_limiter_resets_at_midnight_utc() -> None:
    now = datetime(2026, 12, 8, 23, 59, 0, tzinfo=UTC)
    limiter = RateLimiter({"server_key": 2, "byok": 5}, now=lambda: now)
    limiter.hit("1.2.3.4", "server_key")
    limiter.hit("1.2.3.4", "server_key")
    assert limiter.remaining("1.2.3.4", "server_key") == 0
    assert limiter.remaining("5.6.7.8", "server_key") == 2
    assert limiter.retry_after_s() == 60
    assert limiter.resets_at() == datetime(2026, 12, 9, tzinfo=UTC)
    now = datetime(2026, 12, 9, 0, 0, 1, tzinfo=UTC)
    assert limiter.remaining("1.2.3.4", "server_key") == 2


def make_request(
    headers: dict[str, str], client: tuple[str, int] | None = ("9.9.9.9", 1)
) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": client})


def test_client_ip() -> None:
    # A client sent "198.51.100.1"; the proxy appended the real address.
    forwarded = {"X-Forwarded-For": "198.51.100.1, 203.0.113.7"}
    assert client_ip(make_request(forwarded), trust_forwarded_for=True) == "203.0.113.7"
    assert client_ip(make_request(forwarded), trust_forwarded_for=False) == "9.9.9.9"
    # Two proxies: the client address is the second entry from the right.
    two = {"X-Forwarded-For": "198.51.100.1, 203.0.113.7, 10.0.0.1"}
    assert client_ip(make_request(two), True, hops=2) == "203.0.113.7"
    # Fewer entries than proxies: the request bypassed them, use the peer.
    assert client_ip(make_request({"X-Forwarded-For": "203.0.113.7"}), True, hops=2) == "9.9.9.9"
    assert client_ip(make_request({"X-Forwarded-For": "garbage"}), True) == "9.9.9.9"
    assert client_ip(make_request({}, client=None), True) == "unknown"


# --- logging ---------------------------------------------------------------------------


def test_redact_removes_keys() -> None:
    text = (
        "headers {'x-llm-key': 'sk-ant-api03-abcdefghijkl'} X-LLM-Key: AIzaSyA1234567890abcdefghij "
        "gsk_abcdefghijklmnop"
    )
    cleaned = redact(text)
    for secret in ("abcdefghijkl", "1234567890", "gsk_abcdefgh"):
        assert secret not in cleaned
    assert cleaned.count("[REDACTED]") >= 3


def test_json_logs_carry_job_id_and_hide_keys() -> None:
    logger = logging.getLogger("test.wc.json")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactFilter())
    logger.addHandler(handler)
    logger.propagate = False
    try:
        logger.warning(
            "got key %s",
            "sk-ant-secretsecret",
            extra={"job_id": "abc", "headers": {"X-LLM-Key": "x-llm-key=zzzsecret"}},
        )
        try:
            raise ValueError("boom gsk_secretsecret1")
        except ValueError:
            logger.exception("failed", extra={"job_id": "abc"})
    finally:
        logger.removeHandler(handler)
    first, second = (json.loads(line) for line in stream.getvalue().splitlines())
    assert first["job_id"] == "abc" and first["level"] == "warning"
    assert "secretsecret" not in json.dumps(first) and "zzzsecret" not in json.dumps(first)
    assert "boom" in second["exception"] and "secretsecret1" not in second["exception"]


def test_configure_logging_is_idempotent() -> None:
    logger = configure_logging()
    count = len(logger.handlers)
    assert configure_logging() is logger and len(logger.handlers) == count


# --- OpenAPI export --------------------------------------------------------------------


def test_export_openapi_write_and_check(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "openapi.json"
    assert cli.main(["export-openapi", "--check", "--out", str(out)]) == 1
    assert "out of date" in capsys.readouterr().err
    assert cli.main(["export-openapi", "--out", str(out)]) == 0
    assert cli.main(["export-openapi", "--check", "--out", str(out)]) == 0
    schema = json.loads(out.read_text(encoding="utf-8"))
    assert "/api/jobs" in schema["paths"]
    assert "JobRequest" in schema["components"]["schemas"]


def test_committed_openapi_is_current() -> None:
    assert cli.OPENAPI_PATH.read_text(encoding="utf-8") == cli.openapi_text()


# --- report stage --------------------------------------------------------------------


async def summarize_with(monkeypatch: pytest.MonkeyPatch, writer, budget_s: float = 30.0) -> Job:
    from app.summarize.providers.fake import FakeProvider
    from tests.test_summarize import make_kb

    monkeypatch.setattr(pipeline_module, "write_report", writer)
    job = JobStore(JobsConfig()).create(REQUEST, "https://shop.example/")
    job.kb = make_kb()
    pipe = Pipeline(settings(), providers=lambda config, client, byok: [FakeProvider()])
    async with asyncio.timeout(budget_s) as budget:
        job.warnings.append(str(await pipe._summarize(job, budget)))
    return job


async def test_slow_report_leaves_the_kb_deliverable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(*args, **kwargs):
        await asyncio.sleep(10)

    job = await summarize_with(monkeypatch, slow, budget_s=pipeline_module.REPORT_RESERVE_S + 0.05)
    assert job.warnings == [pipeline_module.REPORT_TIMEOUT] and job.report is None


async def test_report_crash_is_contained(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(*args, **kwargs):
        raise RuntimeError("bug")

    job = await summarize_with(monkeypatch, broken)
    assert job.warnings == [pipeline_module.REPORT_FAILED]
