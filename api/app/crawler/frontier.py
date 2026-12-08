"""Priority frontier: which URL to fetch next.

The score rewards shallow pages, pages whose path names a key topic
(about, pricing, ...), pages many others link to and pages the sitemap marks
as important. It penalizes archives, pagination, query strings and
locale copies. On top of the score, a diversity penalty spreads the crawl
across site sections so one big section (a job board, a blog) cannot fill
the whole page budget. See docs/ARCHITECTURE.md §4.1.
"""

import heapq
import re
from collections import Counter
from dataclasses import dataclass
from itertools import count
from urllib.parse import urlsplit

from app.config import ScoreWeights

KEY_TOPICS = {
    "about", "about-us", "company", "mission", "team", "our-team", "who-we-are",
    "pricing", "price", "prices", "plans",
    "product", "products", "features", "services", "service", "solutions",
    "how-it-works", "customers", "case-studies",
    "docs", "documentation", "guide", "help", "faq", "faqs", "support",
    "contact", "contact-us", "location", "locations",
    "careers", "jobs",
}  # fmt: skip

LOW_VALUE_RE = re.compile(
    r"/(tag|tags|category|categories|author|archive|archives|search|page|comments?)(/|$)"
    r"|/\d{4}/\d{1,2}(/|$)",
    re.IGNORECASE,
)
LOCALE_RE = re.compile(r"^[a-z]{2}([-_][a-z]{2})?$", re.IGNORECASE)
INLINK_CAP = 5
DIVERSITY_CAP = 4  # the penalty stops growing after this many picks from one section


def path_segments(url: str) -> list[str]:
    return [s for s in urlsplit(url).path.lower().split("/") if s]


def section_of(url: str) -> str:
    """The site section of a URL: its first path segment after any locale prefix."""
    segments = [s for s in path_segments(url) if not LOCALE_RE.match(s)]
    return segments[0] if len(segments) > 1 else ""


def locale_of(url: str) -> str | None:
    """The locale prefix of a URL path (``/fr/...`` → ``fr``), if any."""
    segments = path_segments(url)
    return segments[0] if segments and LOCALE_RE.match(segments[0]) else None


def keyword_bonus(url: str) -> float:
    segments = [s for s in path_segments(url) if not LOCALE_RE.match(s)]
    return 1.0 if any(s in KEY_TOPICS for s in segments[:2]) else 0.0


def low_value_penalty(url: str) -> float:
    parts = urlsplit(url)
    if LOW_VALUE_RE.search(parts.path):
        return 1.0
    if parts.query:
        return 0.5
    return 0.0


def score_url(
    url: str,
    depth: int,
    inlinks: int,
    sitemap_priority: float | None,
    home_locale: str | None,
    weights: ScoreWeights,
) -> float:
    locale = locale_of(url)
    locale_penalty = 1.0 if locale is not None and locale != home_locale else 0.0
    return (
        1.0 / (1 + depth)
        + weights.keyword * keyword_bonus(url)
        + weights.inlinks * min(inlinks, INLINK_CAP) / INLINK_CAP
        + weights.sitemap * (sitemap_priority or 0.0)
        - weights.low_value * low_value_penalty(url)
        - weights.locale * locale_penalty
    )


@dataclass
class FrontierEntry:
    url: str
    depth: int
    inlinks: int = 0
    sitemap_priority: float | None = None
    score: float = 0.0


class Frontier:
    """Max-priority queue of URLs with lazy re-scoring.

    When a known URL gains an inlink (or a shallower path), a new heap item is
    pushed with the new score; stale items are skipped when popped.
    """

    def __init__(self, weights: ScoreWeights, home_locale: str | None = None) -> None:
        self._weights = weights
        self._home_locale = home_locale
        # (-priority, sequence, url, base score the priority was computed from)
        self._heap: list[tuple[float, int, str, float]] = []
        self._entries: dict[str, FrontierEntry] = {}
        self._done: set[str] = set()
        self._section_picks: Counter[str] = Counter()
        self._seq = count()

    def __len__(self) -> int:
        return len(self._entries) - len(self._done & self._entries.keys())

    def __bool__(self) -> bool:
        return len(self) > 0

    def seen(self, url: str) -> bool:
        return url in self._entries or url in self._done

    def add(
        self,
        url: str,
        depth: int,
        *,
        from_link: bool = True,
        sitemap_priority: float | None = None,
    ) -> None:
        """Add a URL, or update a queued one (more inlinks, shallower depth)."""
        if url in self._done:
            return
        entry = self._entries.get(url)
        if entry is None:
            entry = FrontierEntry(url=url, depth=depth)
            self._entries[url] = entry
        else:
            entry.depth = min(entry.depth, depth)
        if from_link:
            entry.inlinks += 1
        if sitemap_priority is not None:
            entry.sitemap_priority = max(entry.sitemap_priority or 0.0, sitemap_priority)
        entry.score = score_url(
            url,
            entry.depth,
            entry.inlinks,
            entry.sitemap_priority,
            self._home_locale,
            self._weights,
        )
        self._push(entry)

    def _diversity_penalty(self, url: str) -> float:
        """Lower the priority of sections we have already picked pages from."""
        section = section_of(url)
        if not section:
            return 0.0
        return self._weights.diversity * min(self._section_picks[section], DIVERSITY_CAP)

    def _push(self, entry: FrontierEntry) -> None:
        priority = entry.score - self._diversity_penalty(entry.url)
        heapq.heappush(self._heap, (-priority, next(self._seq), entry.url, entry.score))

    def mark_done(self, url: str) -> None:
        """Record a URL as handled (e.g. the final URL after a redirect)."""
        self._done.add(url)

    def take(self, url: str) -> FrontierEntry | None:
        """Remove a specific pending URL out of priority order (used for the start page)."""
        entry = self._entries.get(url)
        if entry is None or url in self._done:
            return None
        self._done.add(url)
        self._section_picks[section_of(url)] += 1
        return entry

    def pop(self) -> FrontierEntry | None:
        """Return the pending URL with the highest priority (score minus diversity penalty).

        Penalties only grow, so an item whose penalty grew since it was pushed is
        re-pushed with its new priority instead of being returned.
        """
        while self._heap:
            neg_priority, _, url, base_score = heapq.heappop(self._heap)
            entry = self._entries.get(url)
            if entry is None or url in self._done or base_score != entry.score:
                continue  # stale item
            priority = entry.score - self._diversity_penalty(url)
            if priority < -neg_priority:
                self._push(entry)
                continue
            self._done.add(url)
            self._section_picks[section_of(url)] += 1
            return entry
        return None
