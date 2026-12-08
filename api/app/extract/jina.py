"""Jina Reader fallback for pages that only JavaScript fills in (ADR-003).

``GET https://r.jina.ai/<url>`` renders the page in Jina's browser and
returns Markdown. It is free without a key but rate-limited, so a job makes at
most ``jina_max_calls`` calls and only for pages that ``jsdetect`` flags. The
target URL has already passed the SSRF guard; the request itself goes only to
the fixed Jina host.
"""

import re
from dataclasses import dataclass
from types import TracebackType

import httpx

from app.config import ExtractConfig

_HEADER_RE = re.compile(r"^(Title|URL Source|Published Time|Warning):\s*(.*)$")
_CONTENT_MARKER = "Markdown Content:"


class JinaError(Exception):
    """Jina Reader could not return content for a page."""


@dataclass(frozen=True)
class JinaPage:
    title: str
    markdown: str


def parse_jina_response(body: str) -> JinaPage:
    """Split Jina's ``Title: / URL Source: / Markdown Content:`` envelope."""
    lines = body.replace("\r\n", "\n").split("\n")
    title = ""
    for index, line in enumerate(lines):
        if line.strip() == _CONTENT_MARKER:
            return JinaPage(title, "\n".join(lines[index + 1 :]).strip())
        match = _HEADER_RE.match(line)
        if match is None and line.strip():
            break  # no envelope: the whole body is Markdown
        if match is not None and match.group(1) == "Title":
            title = match.group(2).strip()
    return JinaPage(title, body.strip())


class JinaReader:
    def __init__(
        self,
        config: ExtractConfig,
        user_agent: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config
        self.calls_left = config.jina_max_calls
        self.calls_made = 0
        self._own_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.jina_timeout_s),
            follow_redirects=False,
            headers={"User-Agent": user_agent, "Accept": "text/plain"},
        )

    async def __aenter__(self) -> "JinaReader":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._own_client:
            await self._client.aclose()

    def reserve(self) -> bool:
        """Take one call from this job's budget; False when it is used up."""
        if self.calls_left <= 0:
            return False
        self.calls_left -= 1
        return True

    async def read(self, url: str) -> JinaPage:
        target = self.config.jina_base_url + url
        self.calls_made += 1
        try:
            async with self._client.stream("GET", target) as response:
                if response.status_code != 200:
                    raise JinaError(f"HTTP {response.status_code}")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > self.config.jina_max_bytes:
                        raise JinaError("response too large")
        except httpx.TimeoutException as exc:
            raise JinaError("timeout") from exc
        except httpx.HTTPError as exc:
            raise JinaError(type(exc).__name__) from exc
        page = parse_jina_response(body.decode("utf-8", errors="replace"))
        if not page.markdown:
            raise JinaError("empty response")
        return page
