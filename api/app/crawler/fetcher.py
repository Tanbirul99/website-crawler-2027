"""HTTP fetching with SSRF checks on every hop, size caps and politeness."""

import asyncio
import re
import time
from dataclasses import dataclass, field

import httpx

from app.config import CrawlConfig
from app.crawler.normalize import in_scope, normalize_url
from app.security.ssrf import (
    Resolver,
    UrlRejectedError,
    check_peer_address,
    check_url,
    system_resolver,
)

REDIRECT_CODES = {301, 302, 303, 307, 308}
HTML_TYPES = {"text/html", "application/xhtml+xml"}
META_CHARSET_RE = re.compile(rb"""<meta[^>]+charset=["']?\s*([a-zA-Z0-9_\-]+)""", re.IGNORECASE)


class FetchError(Exception):
    """A URL that could not be fetched. ``reason`` is a stable machine code."""

    def __init__(self, reason: str, detail: str = "", status_code: int | None = None) -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail
        self.status_code = status_code


@dataclass
class FetchResult:
    requested_url: str
    final_url: str
    status_code: int
    content_type: str
    body: bytes
    encoding: str | None
    elapsed_ms: int
    redirects: list[str] = field(default_factory=list)

    def text(self) -> str:
        encoding = self.encoding
        if encoding is None:
            match = META_CHARSET_RE.search(self.body[:4096])
            encoding = match.group(1).decode("ascii") if match else "utf-8"
        try:
            return self.body.decode(encoding, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")


class Throttle:
    """Spaces out request starts by at least ``delay`` seconds."""

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            pause = self._next - loop.time()
            if pause > 0:
                await asyncio.sleep(pause)
            self._next = loop.time() + self.delay


def _peer_address(response: httpx.Response) -> object:
    stream = response.extensions.get("network_stream")
    if stream is None:
        return None
    try:
        return stream.get_extra_info("server_addr")
    except Exception:  # noqa: BLE001 - transports differ; missing info is not fatal
        return None


class Fetcher:
    def __init__(self, config: CrawlConfig, resolver: Resolver = system_resolver) -> None:
        self._config = config
        self._resolver = resolver
        self._throttle = Throttle(config.min_delay_s)
        self._client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=config.request_timeout_s,
            headers={
                "User-Agent": config.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "en,bn;q=0.8,*;q=0.5",
            },
        )

    async def __aenter__(self) -> "Fetcher":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    def set_crawl_delay(self, seconds: float) -> None:
        """Apply a robots.txt Crawl-delay (never faster than our own minimum)."""
        capped = min(seconds, self._config.max_crawl_delay_s)
        self._throttle.delay = max(self._throttle.delay, capped)

    async def validate(self, url: str) -> None:
        """Raise ``UrlRejectedError`` unless ``url`` is safe to request."""
        await check_url(url, self._resolver)

    async def fetch(
        self,
        url: str,
        *,
        max_bytes: int | None = None,
        html_only: bool = True,
        scope_host: str | None = None,
    ) -> FetchResult:
        """GET ``url`` following redirects manually; every hop is SSRF-checked.

        ``scope_host``: when set, a redirect leaving that site is an error.
        """
        max_bytes = max_bytes or self._config.max_body_bytes
        started = time.perf_counter()
        current = url
        chain: list[str] = []

        for _ in range(self._config.max_redirects + 1):
            try:
                await self.validate(current)
            except UrlRejectedError as exc:
                raise FetchError(exc.code, exc.message) from exc
            await self._throttle.wait()

            try:
                response = await self._client.send(
                    self._client.build_request("GET", current), stream=True
                )
            except httpx.TimeoutException as exc:
                raise FetchError(
                    "timeout", f"No response within {self._config.request_timeout_s}s"
                ) from exc
            except httpx.InvalidURL as exc:
                # httpx pre-builds the next request from a Location header even
                # with redirects disabled; a malformed one raises here.
                raise FetchError("fetch_error", "Invalid redirect target") from exc
            except httpx.HTTPError as exc:
                raise FetchError("fetch_error", type(exc).__name__) from exc

            try:
                try:
                    check_peer_address(_peer_address(response))
                except UrlRejectedError as exc:
                    raise FetchError(exc.code, exc.message) from exc

                location = response.headers.get("location")
                if response.status_code in REDIRECT_CODES and location:
                    target = normalize_url(location, base=current)
                    if target is None:
                        raise FetchError("fetch_error", "Invalid redirect target")
                    if scope_host and not in_scope(target, scope_host):
                        raise FetchError("out_of_scope_redirect", target)
                    if target == current or target in chain:
                        raise FetchError("too_many_redirects", "Redirect loop")
                    chain.append(current)
                    current = target
                    continue

                if response.status_code >= 400:
                    raise FetchError(
                        "http_error", f"HTTP {response.status_code}", response.status_code
                    )

                content_type = (
                    response.headers.get("content-type", "").split(";")[0].strip().lower()
                )
                if html_only and content_type not in HTML_TYPES:
                    raise FetchError("non_html", content_type or "unknown")

                body = await self._read_capped(response, max_bytes)
                return FetchResult(
                    requested_url=url,
                    final_url=current,
                    status_code=response.status_code,
                    content_type=content_type,
                    body=body,
                    encoding=response.charset_encoding,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                    redirects=chain,
                )
            finally:
                await response.aclose()

        raise FetchError("too_many_redirects", f"More than {self._config.max_redirects} redirects")

    @staticmethod
    async def _read_capped(response: httpx.Response, max_bytes: int) -> bytes:
        declared = response.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > max_bytes:
            raise FetchError("too_large", f"{declared} bytes")
        chunks: list[bytes] = []
        size = 0
        try:
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise FetchError("too_large", f"more than {max_bytes} bytes")
                chunks.append(chunk)
        except httpx.HTTPError as exc:
            raise FetchError("fetch_error", type(exc).__name__) from exc
        return b"".join(chunks)
