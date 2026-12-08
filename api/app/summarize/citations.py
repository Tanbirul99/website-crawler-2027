"""Citation validation and coverage (ARCHITECTURE §4.3).

Unknown source ids are dropped, items left without a source are removed, and
coverage is the share of items that cited at least one valid source.
"""

import re
from dataclasses import dataclass

from app.models import Claim, FaqEntry, Item, ReportBody

CLAIM_SECTIONS = (
    "overview",
    "audience",
    "how_it_works",
    "pricing",
    "contact_and_location",
    "key_facts",
    "trust_signals",
)
SOURCE_ID = re.compile(r"[Ss]\s*(\d+)")


@dataclass(frozen=True)
class CitationCheck:
    body: ReportBody
    coverage: float
    items: int
    removed: int


def normalize_id(raw: str) -> str | None:
    match = SOURCE_ID.search(raw)
    return f"S{int(match.group(1))}" if match else None


def clean_sources(sources: list[str], valid: set[str]) -> list[str]:
    out: list[str] = []
    for raw in sources:
        sid = normalize_id(raw)
        if sid in valid and sid not in out:
            out.append(sid)
    return out


def validate(body: ReportBody, valid_ids: set[str]) -> CitationCheck:
    total = 0
    good = 0

    def keep_claims(claims: list[Claim]) -> list[Claim]:
        nonlocal total, good
        kept = []
        for claim in claims:
            total += 1
            sources = clean_sources(claim.sources, valid_ids)
            if sources and claim.text.strip():
                good += 1
                kept.append(claim.model_copy(update={"sources": sources}))
        return kept

    update: dict[str, object] = {name: keep_claims(getattr(body, name)) for name in CLAIM_SECTIONS}

    offerings: list[Item] = []
    for item in body.offerings:
        total += 1
        sources = clean_sources(item.sources, valid_ids)
        if sources and item.name.strip():
            good += 1
            offerings.append(item.model_copy(update={"sources": sources}))
    update["offerings"] = offerings

    faq: list[FaqEntry] = []
    for entry in body.faq:
        total += 1
        sources = clean_sources(entry.answer.sources, valid_ids)
        if sources and entry.question.strip() and entry.answer.text.strip():
            good += 1
            answer = entry.answer.model_copy(update={"sources": sources})
            faq.append(entry.model_copy(update={"answer": answer}))
    update["faq"] = faq

    coverage = round(good / total, 3) if total else 1.0
    return CitationCheck(body.model_copy(update=update), coverage, total, total - good)
