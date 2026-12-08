"""Write the plain-language report from a knowledge base (ARCHITECTURE §4.3/§4.4)."""

import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.config import LLMConfig
from app.models import DeveloperKB, LengthTier, Report, ReportBody, ReportMeta, ReportSource
from app.summarize import prompts
from app.summarize.budget import Source, select_sources
from app.summarize.citations import CLAIM_SECTIONS, CitationCheck, normalize_id, validate
from app.summarize.providers.base import LLMProvider, ProviderError
from app.summarize.router import Caller, ProviderRouter
from app.summarize.schemas import PageNotes, PageNotesBatch
from app.summarize.strategy import Strategy, batches, bounded_gather, choose

logger = logging.getLogger("app.summarize")

Language = Literal["en", "bn"]
TierChoice = Literal["auto", "brief", "standard", "extended"]

# Added to not_found when a key section is empty and the model did not say so itself.
MISSING_NOTES: dict[str, dict[Language, tuple[str, tuple[str, ...]]]] = {
    "pricing": {
        "en": ("Prices or plans", ("pric", "cost", "fee", "plan")),
        "bn": ("দাম বা প্ল্যানের তথ্য", ("দাম", "মূল্য", "খরচ", "ফি")),
    },
    "contact_and_location": {
        "en": ("Contact details or location", ("contact", "address", "location", "phone")),
        "bn": ("যোগাযোগের তথ্য বা ঠিকানা", ("যোগাযোগ", "ঠিকানা", "ফোন")),
    },
}


def choose_tier(kb: DeveloperKB, requested: TierChoice, config: LLMConfig) -> LengthTier:
    if requested != "auto":
        return requested
    words = sum(page.word_count for page in kb.pages)
    if words <= config.brief_max_words:
        return "brief"
    if words <= config.standard_max_words:
        return "standard"
    return "extended"


@dataclass
class Draft:
    body: ReportBody
    sources: list[Source]
    strategy: Strategy
    coverage: float
    model: str


def _render_sources(sources: list[Source]) -> str:
    return "\n\n".join(source.render() for source in sources)


def _render_notes(notes: list[PageNotes], sources: list[Source]) -> str:
    titles = {s.id: s for s in sources}
    lines: list[str] = []
    for note in notes:
        source = titles[note.source_id]
        lines.append(f"[{note.source_id}] {source.title} ({source.url}) — {note.topic}")
        lines.extend(f"- {fact}" for fact in note.facts)
        lines.append("")
    return "\n".join(lines).strip()


class ReportWriter:
    def __init__(
        self,
        kb: DeveloperKB,
        *,
        language: Language,
        tier: LengthTier,
        config: LLMConfig,
    ) -> None:
        self.kb = kb
        self.language = language
        self.tier = tier
        self.config = config
        self.system = prompts.system_prompt(language, tier)
        self.site_name = kb.site.title or kb.site.host
        self.site_url = kb.site.start_url

    async def draft(self, provider: LLMProvider, call: Caller) -> Draft:
        sources = select_sources(
            self.kb.pages,
            context_tokens=provider.context_tokens,
            job_tokens=provider.job_tokens,
            config=self.config,
        )
        strategy = choose(sources, provider.context_tokens, self.config)
        if strategy == "single_pass":
            user = prompts.render(
                "single",
                site_name=self.site_name,
                site_url=self.site_url,
                sources=_render_sources(sources),
            )
        else:
            notes = await self._map(sources, provider, call)
            user = prompts.render(
                "reduce",
                site_name=self.site_name,
                site_url=self.site_url,
                notes=_render_notes(notes, sources),
            )
        body = await call(self.system, user, ReportBody, step="reduce")
        check = validate(body, {s.id for s in sources})
        if check.coverage < self.config.min_citation_coverage:
            check = await self._repair(check, sources, call)
        return Draft(check.body, sources, strategy, check.coverage, provider.model_for("reduce"))

    async def _map(
        self, sources: list[Source], provider: LLMProvider, call: Caller
    ) -> list[PageNotes]:
        groups = batches(sources, provider.context_tokens, self.config)
        map_system = prompts.system_prompt("en", self.tier)
        calls = [
            call(
                map_system,
                prompts.render(
                    "map",
                    site_name=self.site_name,
                    site_url=self.site_url,
                    sources=_render_sources(group),
                ),
                PageNotesBatch,
                step="map",
            )
            for group in groups
        ]
        results = await bounded_gather(calls, self.config.map_concurrency)
        known = {s.id for s in sources}
        notes: dict[str, PageNotes] = {}
        for batch in results:
            for note in batch.notes:
                sid = normalize_id(note.source_id)
                if sid in known and sid not in notes:
                    notes[sid] = note.model_copy(update={"source_id": sid})
        return [notes[s.id] for s in sources if s.id in notes]

    async def _repair(
        self, check: CitationCheck, sources: list[Source], call: Caller
    ) -> CitationCheck:
        user = prompts.render(
            "repair",
            source_ids=", ".join(s.id for s in sources),
            report=check.body.model_dump_json(indent=1),
            sources=_render_sources(sources),
        )
        try:
            repaired = await call(self.system, user, ReportBody, step="repair")
        except ProviderError as exc:
            logger.warning("citation repair failed", extra={"detail": str(exc)})
            return check
        second = validate(repaired, {s.id for s in sources})
        return second if second.coverage >= check.coverage else check


def report_words(body: ReportBody) -> int:
    texts = [body.one_liner, *body.not_found]
    for name in CLAIM_SECTIONS:
        texts.extend(claim.text for claim in getattr(body, name))
    texts.extend(f"{item.name} {item.description}" for item in body.offerings)
    texts.extend(f"{entry.question} {entry.answer.text}" for entry in body.faq)
    return sum(len(text.split()) for text in texts)


def complete_not_found(body: ReportBody, language: Language) -> list[str]:
    not_found = [item.strip() for item in body.not_found if item.strip()]
    lowered = " ".join(not_found).lower()
    for section, notes in MISSING_NOTES.items():
        label, keywords = notes[language]
        if not getattr(body, section) and not any(k in lowered for k in keywords):
            not_found.append(label)
    return not_found


def assemble(
    draft: Draft,
    *,
    kb: DeveloperKB,
    provider: LLMProvider,
    language: Language,
    tier: LengthTier,
    config: LLMConfig,
    now: datetime,
) -> Report:
    body = draft.body
    body = body.model_copy(
        update={
            "site_name": body.site_name.strip() or kb.site.title or kb.site.host,
            "not_found": complete_not_found(body, language),
        }
    )
    meta = ReportMeta(
        pages_used=len(draft.sources),
        provider=provider.name,
        model=draft.model,
        strategy=draft.strategy,
        citation_coverage=draft.coverage,
        reading_minutes=max(1, math.ceil(report_words(body) / config.reading_wpm)),
        generated_at=now,
        prompt_version=prompts.PROMPT_VERSION,
    )
    return Report(
        **body.model_dump(),
        site_url=kb.site.start_url,
        language=language,
        length_tier=tier,
        sources=[
            ReportSource(id=s.id, page_id=s.page_id, url=s.url, title=s.title)
            for s in draft.sources
        ],
        meta=meta,
    )


async def write_report(
    kb: DeveloperKB,
    router: ProviderRouter,
    config: LLMConfig,
    *,
    language: Language = "en",
    length_tier: TierChoice = "auto",
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Report:
    """Write the report with the first provider in the chain that succeeds.

    Raises ``ChainExhaustedError`` when no provider could write it.
    """
    tier = choose_tier(kb, length_tier, config)
    writer = ReportWriter(kb, language=language, tier=tier, config=config)
    draft, provider = await router.run(writer.draft)
    return assemble(
        draft, kb=kb, provider=provider, language=language, tier=tier, config=config, now=now()
    )


SECTION_TITLES: dict[str, dict[Language, str]] = {
    "overview": {"en": "Overview", "bn": "সংক্ষিপ্ত পরিচিতি"},
    "offerings": {"en": "What it offers", "bn": "কী কী দেয়"},
    "audience": {"en": "Who it is for", "bn": "কাদের জন্য"},
    "how_it_works": {"en": "How it works", "bn": "কীভাবে কাজ করে"},
    "pricing": {"en": "Pricing", "bn": "দাম"},
    "contact_and_location": {"en": "Contact and location", "bn": "যোগাযোগ ও ঠিকানা"},
    "key_facts": {"en": "Key facts", "bn": "গুরুত্বপূর্ণ তথ্য"},
    "trust_signals": {"en": "Trust signals", "bn": "বিশ্বাসযোগ্যতার চিহ্ন"},
    "faq": {"en": "Questions and answers", "bn": "প্রশ্ন ও উত্তর"},
    "not_found": {"en": "Not found on the website", "bn": "ওয়েবসাইটে পাওয়া যায়নি"},
    "sources": {"en": "Sources", "bn": "উৎস"},
}


def render_markdown(report: Report) -> str:
    """A readable Markdown version of the report (CLI and eval output)."""
    lang = report.language

    def cite(sources: list[str]) -> str:
        return " " + "".join(f"[{s}]" for s in sources) if sources else ""

    out = [f"# {report.site_name}", "", f"_{report.one_liner}_", ""]
    for name in (
        "overview",
        "offerings",
        "audience",
        "how_it_works",
        "pricing",
        "contact_and_location",
        "key_facts",
        "trust_signals",
        "faq",
        "not_found",
    ):
        value = getattr(report, name)
        if not value:
            continue
        out += [f"## {SECTION_TITLES[name][lang]}", ""]
        for entry in value:
            if name == "offerings":
                out.append(f"- **{entry.name}**: {entry.description}{cite(entry.sources)}")
            elif name == "faq":
                out.append(
                    f"- **{entry.question}** {entry.answer.text}{cite(entry.answer.sources)}"
                )
            elif name == "not_found":
                out.append(f"- {entry}")
            else:
                out.append(f"- {entry.text}{cite(entry.sources)}")
        out.append("")
    out += [f"## {SECTION_TITLES['sources'][lang]}", ""]
    out += [f"- [{s.id}] {s.title}: {s.url}" for s in report.sources]
    meta = report.meta
    out += [
        "",
        f"<!-- {report.site_type} · {report.length_tier} · {meta.provider}/{meta.model} · "
        f"{meta.strategy} · coverage {meta.citation_coverage:.0%} · "
        f"{meta.reading_minutes} min · prompt {meta.prompt_version} -->",
    ]
    return "\n".join(out).strip() + "\n"
