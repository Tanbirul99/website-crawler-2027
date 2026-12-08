"""Per-IP daily job counters in memory (reset at midnight UTC).

Two buckets: ``server_key`` (a report on the server's free LLM quota) and
``byok`` (the visitor's own key, or no report). Counters live only in this
process: a restart resets them, which is acceptable for a free demo (ADR-004).
"""

import ipaddress
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

from starlette.requests import Request

Bucket = str  # "server_key" | "byok"


class RateLimiter:
    def __init__(
        self,
        limits: dict[Bucket, int],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.limits = limits
        self.now = now
        self._day: date | None = None
        self._counts: dict[tuple[str, Bucket], int] = {}

    def _roll(self) -> None:
        today = self.now().date()
        if today != self._day:
            self._day = today
            self._counts.clear()

    def used(self, client: str, bucket: Bucket) -> int:
        self._roll()
        return self._counts.get((client, bucket), 0)

    def remaining(self, client: str, bucket: Bucket) -> int:
        return max(self.limits[bucket] - self.used(client, bucket), 0)

    def hit(self, client: str, bucket: Bucket) -> None:
        self._roll()
        self._counts[(client, bucket)] = self._counts.get((client, bucket), 0) + 1

    def resets_at(self) -> datetime:
        tomorrow = self.now().date() + timedelta(days=1)
        return datetime.combine(tomorrow, time.min, tzinfo=UTC)

    def retry_after_s(self) -> int:
        return max(int((self.resets_at() - self.now()).total_seconds()), 1)


def client_ip(request: Request, trust_forwarded_for: bool) -> str:
    """The caller's IP: first ``X-Forwarded-For`` hop when the proxy is trusted."""
    if trust_forwarded_for:
        first = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(first))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"
