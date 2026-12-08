"""robots.txt policy (RFC 9309) for our User-Agent."""

from dataclasses import dataclass

from protego import Protego

from app.config import USER_AGENT_TOKEN


@dataclass(frozen=True)
class RobotsPolicy:
    """What robots.txt allows us to do.

    ``status`` records how the file was obtained:
    ``ok`` (parsed), ``missing`` (4xx: everything allowed) or
    ``unavailable`` (5xx or network error: everything disallowed, as RFC 9309
    section 2.3.1.4 requires).
    """

    status: str
    parser: Protego | None = None

    @classmethod
    def from_text(cls, text: str) -> "RobotsPolicy":
        return cls(status="ok", parser=Protego.parse(text))

    @classmethod
    def missing(cls) -> "RobotsPolicy":
        return cls(status="missing")

    @classmethod
    def unavailable(cls) -> "RobotsPolicy":
        return cls(status="unavailable")

    def can_fetch(self, url: str) -> bool:
        if self.status == "missing":
            return True
        if self.status == "unavailable" or self.parser is None:
            return False
        return bool(self.parser.can_fetch(url, USER_AGENT_TOKEN))

    def crawl_delay(self) -> float | None:
        if self.parser is None:
            return None
        delay = self.parser.crawl_delay(USER_AGENT_TOKEN)
        return float(delay) if delay is not None else None

    def sitemaps(self) -> list[str]:
        return list(self.parser.sitemaps) if self.parser is not None else []
