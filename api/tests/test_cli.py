from datetime import UTC, datetime

import pytest

from app import cli
from app.crawler.engine import CrawlError
from app.crawler.models import CrawlProgress, CrawlResult, CrawlStats, FetchedPage, SkipRecord
from app.extract.content import PageMetadata


def fake_result() -> CrawlResult:
    page = FetchedPage(
        rank=1,
        url="https://shop.example/",
        final_url="https://shop.example/",
        depth=0,
        score=1.2,
        status_code=200,
        title="A very long page title that will certainly be shortened in the table",
        text="hello",
        markdown="hello",
        metadata=PageMetadata(title="Shop", site_name="Shop"),
        extraction="trafilatura",
        word_count=1,
        content_hash="abc",
        links_found=3,
        fetched_at=datetime.now(UTC),
        elapsed_ms=12,
    )
    return CrawlResult(
        start_url="https://shop.example/",
        site_host="shop.example",
        pages=[page],
        skipped=[SkipRecord(url="https://shop.example/x", reason="non_html")],
        warnings=["Sitemap skipped"],
        stats=CrawlStats(fetch_attempts=2, pages_accepted=1, pages_skipped=1),
    )


def test_crawl_command_prints_ranked_table(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_crawl(url, config, *, max_pages, max_depth, on_progress):
        assert (max_pages, max_depth) == (5, 1)
        on_progress(CrawlProgress(pages_done=1, pages_queued=0, current_url=url))
        return fake_result()

    monkeypatch.setattr(cli, "crawl", fake_crawl)

    code = cli.main(["crawl", "https://shop.example", "--max-pages", "5", "--max-depth", "1"])

    out, err = capsys.readouterr()
    assert code == 0
    assert "https://shop.example/" in out
    assert "…" in out  # long title shortened
    assert "non_html" in out
    assert "Sitemap skipped" in out
    assert "Accepted 1 pages from 2 fetches" in out
    assert "[1 pages, 0 queued]" in err


def test_crawl_command_reports_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def failing_crawl(*args, **kwargs):
        raise CrawlError("blocked_url", "Local addresses are not allowed.")

    monkeypatch.setattr(cli, "crawl", failing_crawl)

    code = cli.main(["crawl", "http://localhost", "--quiet"])

    assert code == 2
    assert "blocked_url" in capsys.readouterr().err


def test_kb_command_writes_the_knowledge_base(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    seen = {}

    async def fake_crawl(url, config, *, max_pages, max_depth, on_progress):
        seen["jina"] = config.extract.jina_enabled
        return fake_result()

    monkeypatch.setattr(cli, "crawl", fake_crawl)
    out_dir = tmp_path / "kb"

    code = cli.main(["kb", "https://shop.example", "--out", str(out_dir), "--no-jina"])

    assert code == 0 and seen["jina"] is False
    names = {p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*") if p.is_file()}
    assert names == {
        "llms.txt",
        "llms-full.txt",
        "chunks.jsonl",
        "manifest.json",
        "sitemap-tree.json",
        "pages/index.md",
    }
    assert (out_dir / "llms.txt").read_text(encoding="utf-8").startswith("# Shop\n")
    out = capsys.readouterr().out
    assert "Accepted 1 pages" in out  # crawl table printed first
    assert "pages:  1 (trafilatura 1)" in out
    assert "chunks: 1 (tokens min" in out


def test_kb_command_refuses_a_non_empty_folder_without_force(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    async def fake_crawl(*args, **kwargs):
        return fake_result()

    monkeypatch.setattr(cli, "crawl", fake_crawl)
    (tmp_path / "notes.txt").write_text("keep me")
    (tmp_path / "pages").mkdir()
    (tmp_path / "pages" / "old.md").write_text("stale")

    assert cli.main(["kb", "https://shop.example", "--out", str(tmp_path)]) == 2
    assert "not empty" in capsys.readouterr().err

    assert (
        cli.main(["kb", "https://shop.example", "--out", str(tmp_path), "--force", "--quiet"]) == 0
    )
    assert (tmp_path / "notes.txt").read_text() == "keep me"  # files we do not own stay
    assert not (tmp_path / "pages" / "old.md").exists()  # stale pages are replaced
    out = capsys.readouterr().out
    assert "Accepted" not in out  # --quiet prints only the summary
    assert "Knowledge base for Shop" in out


def test_kb_command_reports_crawl_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    async def failing_crawl(*args, **kwargs):
        raise CrawlError("robots_disallowed", "Not allowed.")

    monkeypatch.setattr(cli, "crawl", failing_crawl)
    assert cli.main(["kb", "https://shop.example", "--out", str(tmp_path / "x")]) == 2
    assert not (tmp_path / "x").exists()


def test_format_kb_without_chunks(tmp_path) -> None:
    from app.extract.kb import build_kb

    result = fake_result()
    result.pages = []
    kb = build_kb(result)
    assert "chunks: 0" in cli.format_kb(kb, tmp_path)


def test_report_command_prints_the_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path
) -> None:
    async def fake_crawl(url, config, *, max_pages, max_depth, on_progress):
        return fake_result()

    monkeypatch.setattr(cli, "crawl", fake_crawl)
    out_json = tmp_path / "report.json"
    code = cli.main(
        [
            "report",
            "https://shop.example",
            "--provider",
            "fake",
            "--lang",
            "bn",
            "--quiet",
            "--json",
            str(out_json),
        ]
    )
    out, err = capsys.readouterr()
    assert code == 0
    assert out.startswith("# Example") and "[S1]" in out
    assert "report: fake/fake-large, single_pass, brief, 1 pages, coverage 100%" in err
    assert '"language": "bn"' in out_json.read_text(encoding="utf-8")


def test_report_command_without_keys_fails_clearly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def fake_crawl(url, config, *, max_pages, max_depth, on_progress):
        return fake_result()

    monkeypatch.setattr(cli, "crawl", fake_crawl)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for provider in ("auto", "claude", "groq"):
        assert cli.main(["report", "https://shop.example", "--provider", provider]) == 3
        assert "no provider available" in capsys.readouterr().err


async def test_chain_for_choices() -> None:
    import httpx
    from pydantic import SecretStr

    from app.config import LLMConfig
    from app.summarize.providers.base import QuotaError

    config = LLMConfig(gemini_api_key=SecretStr("g"), groq_api_key=SecretStr("q"))
    async with httpx.AsyncClient() as client:
        assert [p.name for p in cli.chain_for("groq", config, client)] == ["groq"]
        gemini = [p.name for p in cli.chain_for("gemini", config, client)]
        assert gemini == ["gemini", "gemini-fallback"]
        names = [p.name for p in cli.chain_for("auto", config, client)]
        assert names == ["gemini", "gemini-fallback", "groq"]
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("ANTHROPIC_API_KEY", "k")
            assert [p.name for p in cli.chain_for("claude", config, client)] == ["claude"]

    # A chain that fails entirely is reported, not raised.
    from app.summarize.providers.fake import FakeProvider
    from tests.test_summarize import make_kb

    failing = FakeProvider(errors=[QuotaError("fake", "HTTP 429")])
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(cli, "chain_for", lambda choice, config, client: [failing])
        report, status, router = await cli.make_report(
            make_kb(), "fake", language="en", length_tier="auto"
        )
    assert (
        report is None
        and "rate limited" in status
        and router.skipped == {"fake": "rate limited or out of quota"}
    )
