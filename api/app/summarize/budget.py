"""Token budget: per-page trimming and priority-based page selection (ARCHITECTURE §4.3)."""

import re
from dataclasses import dataclass

from app.config import LLMConfig
from app.extract.chunker import estimate_tokens
from app.models import ExtractedPage

HEADING = re.compile(r"^#{1,6}\s")
MIN_SECTION_CHARS = 60
ELLIPSIS = " …"


@dataclass(frozen=True)
class Source:
    id: str  # S1..Sn in priority order
    page_id: str
    url: str
    title: str
    text: str
    words: int

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text)

    def render(self) -> str:
        return (
            f'<source id="{self.id}" url="{self.url}" title="{self.title}">\n{self.text}\n</source>'
        )


def _sections(markdown: str) -> list[str]:
    sections: list[list[str]] = [[]]
    for line in markdown.splitlines():
        if HEADING.match(line) and any(part.strip() for part in sections[-1]):
            sections.append([])
        sections[-1].append(line)
    return [s for s in ("\n".join(lines).strip() for lines in sections) if s]


def _cut(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[: max(max_chars - len(ELLIPSIS), 0)]
    if " " in cut:
        cut = cut.rsplit(None, 1)[0] if cut[-1] != " " else cut.rstrip()
    return cut + ELLIPSIS


def trim_markdown(markdown: str, cap_tokens: int) -> str:
    """Shorten to about ``cap_tokens``, keeping the start of every section.

    Each section gets an equal share of the budget; short sections pass their
    unused share on to longer ones.
    """
    max_chars = cap_tokens * 4
    markdown = markdown.strip()
    if len(markdown) <= max_chars:
        return markdown
    sections = _sections(markdown)
    separators = 2 * (len(sections) - 1)
    remaining = max_chars - separators
    alloc = [0] * len(sections)
    order = sorted(range(len(sections)), key=lambda i: len(sections[i]))
    for done, index in enumerate(order):
        share = remaining // (len(sections) - done)
        alloc[index] = min(len(sections[index]), share)
        remaining -= alloc[index]
    kept = [
        _cut(section, size)
        for section, size in zip(sections, alloc, strict=True)
        if size >= min(MIN_SECTION_CHARS, len(section))
    ]
    return _cut("\n\n".join(kept), max_chars)


def page_cap(n_pages: int, job_tokens: int, config: LLMConfig) -> int:
    """Tokens per page: the full cap when budget allows, else an even share (not below min)."""
    if n_pages <= 0:
        return config.page_cap_tokens
    return max(config.page_min_tokens, min(config.page_cap_tokens, job_tokens // n_pages))


def select_sources(
    pages: list[ExtractedPage], *, context_tokens: int, job_tokens: int, config: LLMConfig
) -> list[Source]:
    """Take pages in priority order, trimmed, until the job's token budget is used."""
    ordered = sorted((p for p in pages if p.markdown.strip()), key=lambda p: p.rank)
    per_call = max(context_tokens - config.prompt_overhead_tokens, config.page_min_tokens)
    cap = min(page_cap(len(ordered), job_tokens, config), per_call)
    sources: list[Source] = []
    used = 0
    for page in ordered:
        left = job_tokens - used
        if left < config.page_min_tokens and sources:
            break
        text = trim_markdown(page.markdown, min(cap, max(left, config.page_min_tokens)))
        source = Source(
            id=f"S{len(sources) + 1}",
            page_id=page.page_id,
            url=page.final_url,
            title=page.title.replace('"', "'"),
            text=text,
            words=page.word_count,
        )
        sources.append(source)
        used += source.tokens
    return sources
