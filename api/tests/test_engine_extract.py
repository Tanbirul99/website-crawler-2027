"""Extraction inside the crawl loop: Jina Reader fallback for JavaScript shells (mocked)."""

from pathlib import Path

import httpx
import respx

from app.config import CrawlConfig, ExtractConfig
from app.crawler.engine import crawl
from app.crawler.models import CrawlResult
from tests.conftest import link, make_resolver, page, prose

SITE = "https://app.example"
JINA = "https://r.jina.ai/"
HTML = {"content-type": "text/html; charset=utf-8"}
SHELL = (Path(__file__).parent / "fixtures" / "extract" / "spa_shell.html").read_text(
    encoding="utf-8"
)


def with_jina(config: CrawlConfig, **extract) -> CrawlConfig:
    return config.model_copy(update={"extract": ExtractConfig(jina_enabled=True, **extract)})


def mount(router: respx.MockRouter, shells: list[str], extra: dict[str, str] | None = None) -> None:
    router.get(f"{SITE}/robots.txt").respond(404)
    router.get(f"{SITE}/sitemap.xml").respond(404)
    home = page("App home", links=[link(path) for path in [*shells, "/article"]])
    router.get(f"{SITE}/").respond(200, headers=HTML, text=home)
    router.get(f"{SITE}/article").respond(200, headers=HTML, text=page("Article"))
    for path in shells:
        router.get(SITE + path).respond(200, headers=HTML, text=SHELL)
    for path, body in (extra or {}).items():
        router.get(SITE + path).respond(200, headers=HTML, text=body)


def jina_page(request: httpx.Request) -> httpx.Response:
    target = str(request.url).removeprefix(JINA)
    name = target.rsplit("/", 1)[-1]
    body = (
        f"Title: Board {name}\n\nURL Source: {target}\n\nMarkdown Content:\n"
        f"# Board {name}\n\n{prose('board ' + name, 60)}\n\n[Help]({SITE}/help)"
    )
    return httpx.Response(200, text=body)


def by_path(result: CrawlResult) -> dict[str, object]:
    return {p.final_url.removeprefix(SITE) or "/": p for p in result.pages}


async def run(config: CrawlConfig) -> CrawlResult:
    return await crawl(f"{SITE}/", config, resolver=make_resolver(), max_pages=25)


async def test_js_shell_is_read_through_jina_and_its_links_followed(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount(router, ["/board"], {"/help": page("Help center")})
        jina = router.get(url__startswith=JINA).mock(side_effect=jina_page)
        result = await run(with_jina(config))

    pages = by_path(result)
    board = pages["/board"]
    assert board.extraction == "jina" and board.js_shell
    assert board.title == "Orbit Tasks"  # the page's own <title> wins over Jina's
    assert board.markdown.startswith("# Board board")
    assert "/help" in pages  # discovered only through the Jina Markdown
    # Normal pages never go to Jina.
    assert [str(call.request.url) for call in jina.calls] == [f"{JINA}{SITE}/board"]
    assert pages["/article"].extraction in {"trafilatura", "recall", "fallback"}
    assert result.stats.js_shells == 1 and result.stats.jina_calls == 1
    assert result.warnings == []


async def test_jina_calls_are_capped_per_job(config: CrawlConfig) -> None:
    shells = [f"/app{i}" for i in range(7)]
    with respx.mock(assert_all_called=False) as router:
        mount(router, shells, {"/help": page("Help")})
        jina = router.get(url__startswith=JINA).mock(side_effect=jina_page)
        result = await run(with_jina(config, jina_max_calls=5))

    assert jina.call_count == 5
    assert result.stats.js_shells == 7 and result.stats.jina_calls == 5
    skipped = [s for s in result.skipped if s.reason == "no_content"]
    assert len(skipped) == 2
    assert "2 page(s) need JavaScript" in " ".join(result.warnings)


async def test_jina_failure_skips_the_shell_with_a_warning(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount(router, ["/board"])
        router.get(url__startswith=JINA).respond(503)
        result = await run(with_jina(config))

    assert "/board" not in by_path(result)
    assert {s.url: s.reason for s in result.skipped}[f"{SITE}/board"] == "no_content"
    assert any("Jina Reader failed" in w and "HTTP 503" in w for w in result.warnings)
    assert result.stats.jina_calls == 0


async def test_shorter_jina_result_is_not_used(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount(router, ["/board"])
        router.get(url__startswith=JINA).respond(200, text="Markdown Content:\nHi")
        result = await run(with_jina(config))

    assert "/board" not in by_path(result)
    assert result.stats.jina_calls == 1


async def test_without_jina_shells_are_skipped(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount(router, ["/board"])
        jina = router.get(url__startswith=JINA).respond(200, text="never")
        result = await run(config)  # the test config has Jina off

    assert not jina.called
    assert result.stats.js_shells == 1 and result.stats.jina_calls == 0
    assert any("need JavaScript" in w for w in result.warnings)


async def test_page_without_text_is_skipped(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount(router, [], {"/empty": "<html><body><img src='a.png'></body></html>"})
        router.get(f"{SITE}/").respond(
            200, headers=HTML, text=page("App home", links=[link("/empty")])
        )
        result = await run(config)

    assert {s.url: s.detail for s in result.skipped}[f"{SITE}/empty"] == "no readable text found"
