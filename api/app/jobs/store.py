"""In-memory job store (ADR-004): no database, bounded memory, TTL eviction.

All methods are synchronous and never await, so on one asyncio event loop
each call is atomic and needs no lock. Running jobs are never evicted.
"""

import time
import uuid
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import JobsConfig
from app.crawler.models import CrawlProgress
from app.models import (
    FINISHED_STATES,
    DeveloperKB,
    ErrorDetail,
    JobProgress,
    JobRequest,
    JobState,
    JobStatus,
    Report,
    StageTiming,
)
from app.summarize.factory import ByokKey

EXPIRED_IDS_KEPT = 1000


class ApiError(Exception):
    """An error with a public code, returned as ``{"error": {code, message}}``."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers or {}


@dataclass
class Job:
    id: str
    request: JobRequest
    url: str
    created_at: datetime
    expires_at: datetime
    created_mono: float
    state: JobState = "queued"
    finished_at: datetime | None = None
    progress: JobProgress = field(default_factory=JobProgress)
    timings: list[StageTiming] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: ErrorDetail | None = None
    kb: DeveloperKB | None = None
    report: Report | None = None
    # The visitor's own LLM key: kept only until the report stage ends, never logged.
    byok: ByokKey | None = field(default=None, repr=False)
    task: Any = None  # the asyncio.Task running the pipeline

    @property
    def finished(self) -> bool:
        return self.state in FINISHED_STATES

    @contextmanager
    def stage(self, state: JobState) -> Iterator[None]:
        self.state = state
        started = time.perf_counter()
        try:
            yield
        finally:
            elapsed = int((time.perf_counter() - started) * 1000)
            self.timings.append(StageTiming(stage=state, duration_ms=elapsed))

    def on_progress(self, progress: CrawlProgress) -> None:
        self.progress.pages_done = progress.pages_done
        self.progress.pages_queued = progress.pages_queued
        self.progress.current_url = progress.current_url

    def finish(self, state: JobState, now: datetime) -> None:
        self.state = state
        self.finished_at = now
        self.progress.current_url = None

    def fail(self, code: str, message: str, now: datetime) -> None:
        self.error = ErrorDetail(code=code, message=message)
        self.finish("failed", now)

    def status(self) -> JobStatus:
        return JobStatus(
            id=self.id,
            state=self.state,
            url=self.url,
            created_at=self.created_at,
            finished_at=self.finished_at,
            expires_at=self.expires_at,
            progress=self.progress.model_copy(),
            timings=list(self.timings),
            warnings=list(self.warnings),
            error=self.error,
            result_ready=self.kb is not None and self.finished,
        )


class JobStore:
    def __init__(
        self,
        config: JobsConfig,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.config = config
        self.clock = clock
        self.now = now
        self._jobs: dict[str, Job] = {}
        self._expired: deque[str] = deque(maxlen=EXPIRED_IDS_KEPT)

    def __len__(self) -> int:
        return len(self._jobs)

    def running(self) -> list[Job]:
        return [job for job in self._jobs.values() if not job.finished]

    def create(self, request: JobRequest, url: str) -> Job:
        """Register a new job, or raise ``server_busy`` when the server is at capacity."""
        self.evict()
        if len(self.running()) >= self.config.max_concurrent:
            raise ApiError(
                503,
                "server_busy",
                "The server is busy with other websites. Please try again in a minute.",
                {"Retry-After": "30"},
            )
        while len(self._jobs) >= self.config.max_jobs:
            oldest = min(
                (job for job in self._jobs.values() if job.finished),
                key=lambda job: job.created_mono,
            )
            self._drop(oldest.id)
        created = self.now()
        job = Job(
            id=uuid.uuid4().hex,
            request=request,
            url=url,
            created_at=created,
            expires_at=created + timedelta(minutes=self.config.ttl_minutes),
            created_mono=self.clock(),
        )
        job.progress.pages_total_estimate = request.max_pages
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job:
        self.evict()
        job = self._jobs.get(job_id)
        if job is not None:
            return job
        if job_id in self._expired:
            raise ApiError(404, "job_expired", "This job has expired. Please start a new one.")
        raise ApiError(404, "job_not_found", "No job with this id.")

    def evict(self) -> None:
        """Drop finished jobs older than the TTL."""
        cutoff = self.clock() - self.config.ttl_minutes * 60
        for job in list(self._jobs.values()):
            if job.finished and job.created_mono <= cutoff:
                self._drop(job.id)

    def _drop(self, job_id: str) -> None:
        self._jobs.pop(job_id, None)
        self._expired.append(job_id)
