"""Deterministic provider for tests, CI and offline demos. Never calls the network."""

import re
from collections.abc import Sequence

from pydantic import BaseModel

from app.models import Claim, FaqEntry, Item, ReportBody
from app.summarize.providers.base import ProviderError, Step
from app.summarize.schemas import PageNotes, PageNotesBatch

SOURCE_TAG = re.compile(r'<source id="(S\d+)"')
NOTE_TAG = re.compile(r"^\[(S\d+)\]", re.MULTILINE)
SITE = re.compile(r"\((https?://[^)\s]+)\)")


class FakeProvider:
    def __init__(
        self,
        name: str = "fake",
        *,
        context_tokens: int = 100_000,
        job_tokens: int = 40_000,
        errors: Sequence[ProviderError | None] = (),
        bad_citation_calls: int = 0,
    ) -> None:
        self.name = name
        self.context_tokens = context_tokens
        self.job_tokens = job_tokens
        self.errors = list(errors)
        self.bad_citation_calls = bad_citation_calls
        self.calls: list[tuple[Step, str]] = []
        self.prompts: list[tuple[str, str]] = []

    def model_for(self, step: Step) -> str:
        return f"{self.name}-{'small' if step == 'map' else 'large'}"

    async def generate_json[T: BaseModel](
        self, system: str, user: str, schema: type[T], *, step: Step = "reduce"
    ) -> T:
        self.calls.append((step, schema.__name__))
        self.prompts.append((system, user))
        if self.errors:
            error = self.errors.pop(0)
            if error is not None:
                raise error
        if schema is PageNotesBatch:
            return schema.model_validate(self._notes(user).model_dump())
        if schema is ReportBody:
            return schema.model_validate(self._report(system, user, step).model_dump())
        raise TypeError(f"FakeProvider cannot produce {schema.__name__}")

    def _notes(self, user: str) -> PageNotesBatch:
        ids = list(dict.fromkeys(SOURCE_TAG.findall(user)))
        return PageNotesBatch(
            notes=[
                PageNotes(source_id=i, topic=f"Page {i}", facts=[f"Fact from {i}."]) for i in ids
            ]
        )

    def _report(self, system: str, user: str, step: Step) -> ReportBody:
        if step == "repair":
            ids = re.findall(r"Valid source ids: (.*)", user)[0].split(", ")
        else:
            ids = list(dict.fromkeys(SOURCE_TAG.findall(user) or NOTE_TAG.findall(user)))
        if step != "repair" and self.bad_citation_calls > 0:
            self.bad_citation_calls -= 1
            ids = ["S999"]
        bangla = "Bangla" in system and "বাংলা" in system
        first, rest = ids[0] if ids else "S1", ids[1:] or ids[:1]
        site = SITE.search(user)
        about = "এই ওয়েবসাইটটি একটি উদাহরণ।" if bangla else "This website is an example."

        def claim(text: str, sources: list[str]) -> Claim:
            return Claim(text=text, sources=sources)

        return ReportBody(
            site_name="Example",
            site_type="other",
            one_liner=about if not site else f"{about} ({site.group(1)})",
            overview=[claim(about, [first])],
            offerings=[
                Item(name=f"Offering {i}", description=f"Described on page {i}.", sources=[i])
                for i in rest
            ],
            audience=[claim("Anyone who visits.", [first])],
            how_it_works=[],
            pricing=[],
            contact_and_location=[],
            key_facts=[claim(f"Key fact from {i}.", [i]) for i in ids],
            trust_signals=[],
            faq=[FaqEntry(question="What is it?", answer=claim(about, [first]))],
            not_found=[],
        )
