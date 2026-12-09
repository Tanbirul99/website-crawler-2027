"""Report engine tests. Everything runs on FakeProvider or respx mocks: no real LLM calls."""

import json
from datetime import UTC, datetime

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.config import LLMConfig
from app.models import Claim, DeveloperKB, ExtractedPage, FaqEntry, Item, ReportBody, SiteInfo
from app.summarize import prompts
from app.summarize.budget import page_cap, select_sources, trim_markdown
from app.summarize.citations import normalize_id, validate
from app.summarize.factory import ByokKey, build_providers
from app.summarize.providers.base import (
    AuthError,
    BadOutputError,
    OverloadedError,
    QuotaError,
    RefusalError,
    RequestRejectedError,
    TransientError,
)
from app.summarize.providers.claude import ClaudeProvider
from app.summarize.providers.fake import FakeProvider
from app.summarize.providers.gemini import GeminiProvider
from app.summarize.providers.groq import GroqProvider
from app.summarize.providers.http import strict_schema
from app.summarize.report import (
    choose_tier,
    complete_not_found,
    render_markdown,
    report_words,
    write_report,
)
from app.summarize.router import ChainExhaustedError, ProviderRouter
from app.summarize.schemas import PageNotesBatch
from app.summarize.strategy import batches, bounded_gather, choose

NOW = datetime(2026, 12, 8, tzinfo=UTC)
CONFIG = LLMConfig(backoff_s=0)


def make_page(n: int, words: int = 300, sections: int = 3) -> ExtractedPage:
    body = "\n\n".join(
        f"## Section {s}\n\n" + " ".join(f"word{n}_{s}_{i}" for i in range(words // sections))
        for s in range(sections)
    )
    return ExtractedPage(
        page_id=f"page-{n}",
        url=f"https://shop.example/p{n}",
        final_url=f"https://shop.example/p{n}",
        title=f"Page {n}",
        description="",
        rank=n,
        depth=1,
        word_count=words,
        extraction="trafilatura",
        fetched_at=NOW,
        markdown=f"# Page {n}\n\n{body}",
    )


def make_kb(n_pages: int = 4, words: int = 300) -> DeveloperKB:
    pages = [make_page(i, words) for i in reversed(range(n_pages))]  # unsorted on purpose
    return DeveloperKB(
        site=SiteInfo(
            start_url="https://shop.example/", host="shop.example", title="Shop", description=""
        ),
        generated_at=NOW,
        pages=pages,
        chunks=[],
        llms_txt="",
        llms_full_txt="",
        manifest={},
        sitemap_tree={},
    )


def router(*providers, retries: int = 2) -> ProviderRouter:
    async def no_sleep(_: float) -> None:
        return None

    return ProviderRouter(list(providers), retries=retries, backoff_s=0, sleep=no_sleep)


# --- schema and prompts ---------------------------------------------------------------


def test_strict_schema_is_inlined_and_closed() -> None:
    schema = strict_schema(ReportBody)
    text = json.dumps(schema)
    assert "$ref" not in text and "$defs" not in text and '"title"' not in text
    assert schema["additionalProperties"] is False
    assert schema["required"] == list(schema["properties"])
    claim = schema["properties"]["overview"]["items"]
    assert claim["required"] == ["text", "sources"] and claim["additionalProperties"] is False
    assert "saas" in schema["properties"]["site_type"]["enum"]


def test_prompt_render_fills_placeholders_once() -> None:
    text = prompts.render("single", site_name="{{sources}}", site_url="u", sources="S")
    assert "{{sources}} (u)" in text and text.rstrip().endswith("S")
    system = prompts.system_prompt("bn", "brief")
    assert "Bangla" in system and "Length: brief" in system and "{{" not in system


# --- budget ------------------------------------------------------------------------


def test_trim_keeps_the_start_of_every_section() -> None:
    page = make_page(1, words=3000, sections=4)
    trimmed = trim_markdown(page.markdown, 300)
    assert len(trimmed) <= 300 * 4
    for s in range(4):
        assert f"## Section {s}" in trimmed and f"word1_{s}_0" in trimmed
    assert trimmed.endswith("…")
    assert trim_markdown("short text", 300) == "short text"


def test_page_cap_shrinks_with_many_pages_but_not_below_the_minimum() -> None:
    assert page_cap(10, 40_000, CONFIG) == 1500
    assert page_cap(10, 5_000, CONFIG) == 500
    assert page_cap(25, 5_000, CONFIG) == 300


def test_sources_follow_priority_and_respect_the_job_budget() -> None:
    kb = make_kb(10, words=2000)
    sources = select_sources(kb.pages, context_tokens=100_000, job_tokens=40_000, config=CONFIG)
    assert [s.id for s in sources] == [f"S{i}" for i in range(1, 11)]
    assert [s.page_id for s in sources[:2]] == ["page-0", "page-1"]
    assert all(s.tokens <= 1500 for s in sources)

    small = select_sources(kb.pages, context_tokens=5_000, job_tokens=2_000, config=CONFIG)
    assert sum(s.tokens for s in small) <= 2_000 + 300
    assert small[0].page_id == "page-0" and len(small) < 10


# --- strategy ----------------------------------------------------------------------


def test_strategy_and_batches() -> None:
    kb = make_kb(10, words=2000)
    sources = select_sources(kb.pages, context_tokens=100_000, job_tokens=40_000, config=CONFIG)
    assert choose(sources, 100_000, CONFIG) == "single_pass"
    assert choose(sources, 6_000, CONFIG) == "map_reduce"
    groups = batches(sources, 6_000, CONFIG)
    assert [s.id for g in groups for s in g] == [s.id for s in sources]
    assert all(sum(s.tokens for s in g) <= 6_000 - CONFIG.prompt_overhead_tokens for g in groups)
    assert all(len(g) <= CONFIG.batch_max_pages for g in groups)
    wide = batches(sources, 100_000, CONFIG)
    assert [len(g) for g in wide] == [5, 5]
    seven = batches(sources[:7], 100_000, CONFIG)  # a lone tail of 2 is not folded past 5
    assert [len(g) for g in seven] == [5, 2]


async def test_bounded_gather_raises_the_first_error() -> None:
    async def ok(value: int) -> int:
        return value

    async def boom() -> int:
        raise QuotaError("x", "HTTP 429")

    assert await bounded_gather([ok(1), ok(2)], 1) == [1, 2]
    with pytest.raises(QuotaError):
        await bounded_gather([ok(1), boom()], 2)


# --- citations ---------------------------------------------------------------------


def body(**sections) -> ReportBody:
    base = {name: [] for name in ReportBody.model_fields}
    base.update(site_name="Shop", site_type="ecommerce", one_liner="A shop.")
    base.update(sections)
    return ReportBody(**base)


def test_citations_are_normalized_and_unsupported_items_removed() -> None:
    draft = body(
        overview=[Claim(text="A", sources=["s1", "[S2]", "S1"]), Claim(text="B", sources=["S9"])],
        offerings=[Item(name="Tea", description="Hot", sources=["S 2"])],
        faq=[FaqEntry(question="Q?", answer=Claim(text="Ans", sources=[]))],
    )
    check = validate(draft, {"S1", "S2"})
    assert check.coverage == 0.5 and check.items == 4 and check.removed == 2
    assert check.body.overview == [Claim(text="A", sources=["S1", "S2"])]
    assert check.body.offerings[0].sources == ["S2"] and check.body.faq == []
    assert normalize_id(" s012 ") == "S12" and normalize_id("none") is None
    assert validate(body(), {"S1"}).coverage == 1.0


# --- router ------------------------------------------------------------------------


async def test_router_retries_transient_errors_then_succeeds() -> None:
    fake = FakeProvider(errors=[TransientError("fake", "HTTP 503"), None])
    chain = router(fake)
    report = await write_report(make_kb(), chain, CONFIG, now=lambda: NOW)
    assert report.meta.provider == "fake" and len(fake.calls) == 2
    assert [(s.step, s.provider) for s in chain.served] == [("reduce", "fake")]


async def test_router_skips_providers_and_reports_exhaustion() -> None:
    first = FakeProvider("gemini", errors=[QuotaError("gemini", "HTTP 429")])
    second = FakeProvider("groq", errors=[TransientError("groq", "HTTP 500")] * 3)
    chain = router(first, second)
    with pytest.raises(ChainExhaustedError) as caught:
        await write_report(make_kb(), chain, CONFIG)
    assert [f.provider for f in caught.value.failures] == ["gemini", "groq"]
    assert len(first.calls) == 1 and len(second.calls) == 3  # 1 try + 2 retries
    assert "gemini (rate limited or out of quota)" in str(caught.value)
    with pytest.raises(ChainExhaustedError, match="none configured"):
        await router().run(lambda provider, call: None)


async def test_auth_refusal_and_overload_errors_are_not_retried() -> None:
    for error in (
        AuthError("a", "HTTP 401"),
        RefusalError("a", "declined to answer"),
        OverloadedError("a", "HTTP 503"),
    ):
        fake = FakeProvider("a", errors=[error])
        backup = FakeProvider("b")
        report = await write_report(make_kb(), router(fake, backup), CONFIG)
        assert len(fake.calls) == 1 and report.meta.provider == "b"


# --- report ------------------------------------------------------------------------


async def test_single_pass_report_is_complete() -> None:
    fake = FakeProvider()
    report = await write_report(make_kb(4), router(fake), CONFIG, now=lambda: NOW)
    assert fake.calls == [("reduce", "ReportBody")]
    assert report.meta.strategy == "single_pass" and report.meta.pages_used == 4
    assert report.meta.citation_coverage == 1.0
    assert report.meta.prompt_version == prompts.PROMPT_VERSION
    assert report.meta.generated_at == NOW and report.meta.model == "fake-large"
    assert report.site_url == "https://shop.example/" and report.language == "en"
    assert [s.id for s in report.sources] == ["S1", "S2", "S3", "S4"]
    assert report.length_tier == "brief" and report.meta.reading_minutes == 1
    assert "Prices or plans" in report.not_found
    assert '<source id="S1"' in fake.prompts[0][1]


async def test_map_reduce_report_uses_notes_from_every_batch() -> None:
    fake = FakeProvider(context_tokens=4_000, job_tokens=40_000)
    report = await write_report(make_kb(12, words=2000), router(fake), CONFIG)
    steps = [step for step, _ in fake.calls]
    assert steps[-1] == "reduce" and steps.count("map") >= 3
    assert report.meta.strategy == "map_reduce" and report.meta.model == "fake-large"
    reduce_prompt = fake.prompts[-1][1]
    assert "[S1] Page 0" in reduce_prompt and "Fact from S12." in reduce_prompt
    assert {f.sources[0] for f in report.key_facts} == {f"S{i}" for i in range(1, 13)}


async def test_low_coverage_triggers_one_citation_repair() -> None:
    fake = FakeProvider(bad_citation_calls=1)
    report = await write_report(make_kb(), router(fake), CONFIG)
    assert [step for step, _ in fake.calls] == ["reduce", "repair"]
    assert report.meta.citation_coverage == 1.0 and report.overview


async def test_failed_repair_keeps_the_first_draft() -> None:
    fake = FakeProvider(
        bad_citation_calls=1, errors=[None, RequestRejectedError("fake", "HTTP 400")]
    )
    report = await write_report(make_kb(), router(fake), CONFIG)
    assert report.meta.citation_coverage == 0.0 and report.overview == []
    assert report.meta.provider == "fake"


async def test_bangla_flag_reaches_the_prompt_and_the_report() -> None:
    fake = FakeProvider()
    report = await write_report(make_kb(), router(fake), CONFIG, language="bn")
    assert "বাংলা" in fake.prompts[0][0]
    assert report.language == "bn" and "উদাহরণ" in report.one_liner
    assert "দাম বা প্ল্যানের তথ্য" in report.not_found


def test_length_tiers() -> None:
    assert choose_tier(make_kb(4, 300), "auto", CONFIG) == "brief"
    assert choose_tier(make_kb(10, 800), "auto", CONFIG) == "standard"
    assert choose_tier(make_kb(10, 1000), "auto", CONFIG) == "extended"
    assert choose_tier(make_kb(1, 10), "extended", CONFIG) == "extended"


async def test_requested_tier_changes_the_instructions() -> None:
    fake = FakeProvider()
    report = await write_report(make_kb(), router(fake), CONFIG, length_tier="extended")
    assert report.length_tier == "extended" and "Length: extended" in fake.prompts[0][0]


def test_not_found_and_reading_words() -> None:
    draft = body(
        pricing=[Claim(text="Free.", sources=["S1"])],
        not_found=["No contact address given", " "],
    )
    assert complete_not_found(draft, "en") == ["No contact address given"]
    assert report_words(draft) == 2 + 1 + 4


async def test_render_markdown() -> None:
    report = await write_report(make_kb(), router(FakeProvider()), CONFIG, language="bn")
    text = render_markdown(report)
    assert text.startswith("# Example") and "## সংক্ষিপ্ত পরিচিতি" in text
    assert "[S1]" in text and "## উৎস" in text and "single_pass" in text


# --- factory -----------------------------------------------------------------------


async def test_chain_order_byok_then_server_keys() -> None:
    config = LLMConfig(gemini_api_key=SecretStr("g"), groq_api_key=SecretStr("q"))
    async with httpx.AsyncClient() as client:
        chain = build_providers(config, client)
        assert [p.name for p in chain] == ["gemini", "gemini-fallback", "groq"]
        assert chain[1].model_for("reduce") == "gemini-3.1-flash-lite"
        names = [p.name for p in build_providers(config, client, ByokKey("claude", "k"))]
        assert names == ["claude", "gemini", "gemini-fallback", "groq"]
        names = [p.name for p in build_providers(config, client, ByokKey("gemini", "k"))]
        assert names == ["gemini", "gemini-server", "gemini-server-fallback", "groq"]
        single = config.model_copy(update={"gemini_fallback_model": None})
        names = [p.name for p in build_providers(single, client, ByokKey("groq", "k"))]
        assert names == ["groq", "gemini", "groq-server"]
        assert build_providers(LLMConfig(), client) == []
    assert LLMConfig(gemini_api_key="  ").gemini_api_key is None


# --- HTTP providers (respx) --------------------------------------------------------

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
CLAUDE_URL = "https://api.anthropic.com/v1/messages"
NOTES = {"notes": [{"source_id": "S1", "topic": "Home", "facts": ["Sells tea."]}]}


async def call(provider_cls, step="map"):
    async with httpx.AsyncClient() as client:
        provider = provider_cls("KEY-123", CONFIG, client)
        return await provider.generate_json("sys", "user", PageNotesBatch, step=step)


@respx.mock
async def test_gemini_request_and_answer() -> None:
    answer = {"candidates": [{"content": {"parts": [{"text": json.dumps(NOTES)}]}}]}
    route = respx.post(GEMINI_URL).mock(return_value=httpx.Response(200, json=answer))
    result = await call(GeminiProvider)
    assert result.notes[0].facts == ["Sells tea."]
    request = route.calls.last.request
    sent = json.loads(request.content)
    assert request.headers["x-goog-api-key"] == "KEY-123" and "KEY-123" not in str(request.url)
    assert sent["systemInstruction"]["parts"][0]["text"] == "sys"
    assert sent["generationConfig"]["responseMimeType"] == "application/json"
    assert sent["generationConfig"]["responseJsonSchema"]["required"] == ["notes"]


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({"promptFeedback": {"blockReason": "SAFETY"}}, RefusalError),
        ({"candidates": []}, BadOutputError),
        ({"candidates": [{"finishReason": "SAFETY"}]}, RefusalError),
        ({"candidates": [{"finishReason": "MAX_TOKENS"}]}, BadOutputError),
        ({"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]}, BadOutputError),
    ],
)
@respx.mock
async def test_gemini_bad_answers(answer: dict, error: type) -> None:
    respx.post(GEMINI_URL).mock(return_value=httpx.Response(200, json=answer))
    with pytest.raises(error):
        await call(GeminiProvider)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (429, QuotaError),
        (401, AuthError),
        (403, AuthError),
        (500, TransientError),
        (529, OverloadedError),
        (503, OverloadedError),
        (502, TransientError),
        (400, RequestRejectedError),
    ],
)
@respx.mock
async def test_http_errors_are_classified_without_leaking_the_key(status: int, error) -> None:
    respx.post(GROQ_URL).mock(
        return_value=httpx.Response(status, json={"error": {"message": "bad key KEY-123"}})
    )
    with pytest.raises(error) as caught:
        await call(GroqProvider)
    assert "KEY-123" not in str(caught.value) and str(status) in str(caught.value)


@respx.mock
async def test_network_failures_are_transient() -> None:
    respx.post(CLAUDE_URL).mock(side_effect=httpx.ConnectTimeout("slow"))
    with pytest.raises(OverloadedError, match="timed out"):
        await call(ClaudeProvider)
    respx.post(CLAUDE_URL).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(TransientError, match="network"):
        await call(ClaudeProvider)
    respx.post(CLAUDE_URL).mock(return_value=httpx.Response(200, text="<html>"))
    with pytest.raises(TransientError, match="not JSON"):
        await call(ClaudeProvider)


@respx.mock
async def test_groq_request_and_answers() -> None:
    answer = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(NOTES)}}]}
    route = respx.post(GROQ_URL).mock(return_value=httpx.Response(200, json=answer))
    assert (await call(GroqProvider)).notes[0].source_id == "S1"
    request = route.calls.last.request
    sent = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer KEY-123"
    assert sent["model"] == "openai/gpt-oss-120b" and sent["reasoning_effort"] == "low"
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert sent["messages"][0] == {"role": "system", "content": "sys"}

    for choice, error in (
        ({"finish_reason": "length", "message": {}}, BadOutputError),
        ({"finish_reason": "content_filter", "message": {}}, RefusalError),
        ({"finish_reason": "stop", "message": {"content": ""}}, BadOutputError),
    ):
        respx.post(GROQ_URL).mock(return_value=httpx.Response(200, json={"choices": [choice]}))
        with pytest.raises(error):
            await call(GroqProvider)
    respx.post(GROQ_URL).mock(return_value=httpx.Response(200, json={"choices": []}))
    with pytest.raises(BadOutputError):
        await call(GroqProvider)


@respx.mock
async def test_claude_models_per_step_and_refusal() -> None:
    fenced = "```json\n" + json.dumps(NOTES) + "\n```"
    answer = {"stop_reason": "end_turn", "content": [{"type": "text", "text": fenced}]}
    route = respx.post(CLAUDE_URL).mock(return_value=httpx.Response(200, json=answer))
    assert (await call(ClaudeProvider, step="map")).notes
    request = route.calls.last.request
    sent = json.loads(request.content)
    assert sent["model"] == "claude-haiku-5-5" and sent["system"] == "sys"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert request.headers["x-api-key"] == "KEY-123"
    assert request.headers["anthropic-version"] == CONFIG.claude_api_version
    await call(ClaudeProvider, step="reduce")
    assert json.loads(route.calls.last.request.content)["model"] == "claude-opus-5-5"

    for stop, error in (("refusal", RefusalError), ("max_tokens", BadOutputError)):
        respx.post(CLAUDE_URL).mock(
            return_value=httpx.Response(200, json={"stop_reason": stop, "content": []})
        )
        with pytest.raises(error):
            await call(ClaudeProvider)


async def test_fake_provider_rejects_unknown_schemas() -> None:
    with pytest.raises(TypeError):
        await FakeProvider().generate_json("s", "u", Claim)


def test_tests_never_see_real_llm_keys() -> None:
    from app.config import get_settings

    llm = get_settings().llm
    assert llm.gemini_api_key is None and llm.groq_api_key is None
