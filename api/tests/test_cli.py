from datetime import UTC, datetime

import pytest

from app import cli
from app.crawler.engine import CrawlError
from app.crawler.models import CrawlProgress, CrawlResult, CrawlStats, FetchedPage, SkipRecord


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
        html="<p>hello</p>",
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
