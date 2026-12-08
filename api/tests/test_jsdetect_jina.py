"""JS-shell detection and the Jina Reader client (all HTTP mocked)."""

from pathlib import Path

import httpx
import pytest
import respx

from app.config import ExtractConfig
from app.extract.content import extract_content
from app.extract.jina import JinaError, JinaReader, parse_jina_response
from app.extract.jsdetect import is_js_shell, shell_signals

FIXTURES = Path(__file__).parent / "fixtures" / "extract"
JINA = "https://r.jina.ai/"


def fixture_case(name: str) -> tuple[str, str]:
    html = (FIXTURES / f"{name}.html").read_text(encoding="utf-8")
    return html, extract_content(html, f"https://site.example/{name}/").text


def test_spa_shell_is_detected() -> None:
    html, text = fixture_case("spa_shell")
    assert shell_signals(html).empty_mount
    assert is_js_shell(html, text)


@pytest.mark.parametrize("name", ["blog", "docs", "landing", "pricing", "next_ssr"])
def test_server_rendered_pages_are_not_shells(name: str) -> None:
    html, text = fixture_case(name)
    assert not is_js_shell(html, text)


def test_script_heavy_page_without_mount_node_is_a_shell() -> None:
    html = "<html><body><p>Hi</p><script>" + "x=1;" * 500 + "</script></body></html>"
    signals = shell_signals(html)
    assert not signals.empty_mount and signals.script_ratio > 0.9
    assert is_js_shell(html, "Hi")
    assert not is_js_shell(html, "word " * 60)  # enough text: never a shell


def test_external_scripts_do_not_count_towards_the_ratio() -> None:
    html = '<html><body><p>Hi</p><script src="/big.js"></script></body></html>'
    assert shell_signals(html).script_ratio == 0
    assert not is_js_shell(html, "Hi")
    assert shell_signals("").script_ratio == 0


def test_parse_jina_envelope() -> None:
    body = "Title: Orbit\n\nURL Source: https://o.example/\n\nMarkdown Content:\n# Board\n\nText"
    page = parse_jina_response(body)
    assert page.title == "Orbit"
    assert page.markdown == "# Board\n\nText"


def test_parse_jina_plain_markdown() -> None:
    page = parse_jina_response("# Just markdown\n\nTitle: not a header here")
    assert page.title == ""
    assert page.markdown.startswith("# Just markdown")


async def test_reader_fetches_markdown_and_respects_budget() -> None:
    config = ExtractConfig(jina_max_calls=2)
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(f"{JINA}https://o.example/a").respond(
            200, text="Title: A\n\nMarkdown Content:\nHello from Jina"
        )
        async with JinaReader(config, "TestBot/1") as reader:
            assert reader.reserve() and reader.reserve() and not reader.reserve()
            page = await reader.read("https://o.example/a")
    assert page.markdown == "Hello from Jina"
    assert route.calls[0].request.headers["User-Agent"] == "TestBot/1"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(429), "HTTP 429"),
        (httpx.Response(200, text="Title: x\n\nMarkdown Content:\n"), "empty response"),
        (httpx.Response(200, content=b"a" * 200), "response too large"),
        (httpx.TimeoutException("slow"), "timeout"),
        (httpx.ConnectError("down"), "ConnectError"),
    ],
)
async def test_reader_errors(response, message: str) -> None:
    config = ExtractConfig(jina_max_bytes=100)
    async with respx.mock() as mock:
        route = mock.get(f"{JINA}https://o.example/")
        if isinstance(response, Exception):
            route.side_effect = response
        else:
            route.return_value = response
        async with JinaReader(config, "TestBot/1") as reader:
            with pytest.raises(JinaError, match=message):
                await reader.read("https://o.example/")


async def test_reader_with_external_client_leaves_it_open() -> None:
    async with httpx.AsyncClient() as client:
        async with JinaReader(ExtractConfig(), "TestBot/1", client=client):
            pass
        assert not client.is_closed
