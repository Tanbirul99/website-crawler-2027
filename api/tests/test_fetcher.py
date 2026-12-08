import asyncio

import httpx
import pytest
import respx

from app.config import CrawlConfig
from app.crawler.fetcher import Fetcher, FetchError, FetchResult, Throttle, _peer_address
from tests.conftest import make_resolver

HTML = {"content-type": "text/html; charset=utf-8"}


async def fetch(config: CrawlConfig, url: str, **kwargs) -> FetchResult:
    async with Fetcher(config, make_resolver()) as fetcher:
        return await fetcher.fetch(url, **kwargs)


async def fetch_error(config: CrawlConfig, url: str, **kwargs) -> FetchError:
    with pytest.raises(FetchError) as excinfo:
        await fetch(config, url, **kwargs)
    return excinfo.value


@respx.mock
async def test_fetches_html_and_sends_user_agent(config: CrawlConfig) -> None:
    route = respx.get("https://site.example/").respond(200, headers=HTML, text="<p>hi</p>")

    result = await fetch(config, "https://site.example/")

    assert result.final_url == "https://site.example/"
    assert result.text() == "<p>hi</p>"
    assert result.content_type == "text/html"
    assert "WebsiteCrawler2027" in route.calls.last.request.headers["user-agent"]


@respx.mock
async def test_follows_redirects_and_reports_final_url(config: CrawlConfig) -> None:
    respx.get("https://site.example/old").respond(301, headers={"location": "/new/"})
    respx.get("https://site.example/new/").respond(302, headers={"location": "final?utm_source=x"})
    respx.get("https://site.example/new/final").respond(200, headers=HTML, text="ok")

    result = await fetch(config, "https://site.example/old", scope_host="site.example")

    assert result.final_url == "https://site.example/new/final"
    assert result.redirects == ["https://site.example/old", "https://site.example/new/"]


@respx.mock
async def test_trailing_slash_redirect_is_not_a_loop(config: CrawlConfig) -> None:
    # Regression: many real sites redirect /docs to /docs/.
    respx.get("https://site.example/docs").respond(301, headers={"location": "/docs/"})
    respx.get("https://site.example/docs/").respond(200, headers=HTML, text="docs")

    result = await fetch(config, "https://site.example/docs", scope_host="site.example")

    assert result.final_url == "https://site.example/docs/"


@respx.mock
async def test_redirect_to_private_address_is_blocked_before_any_request(
    config: CrawlConfig,
) -> None:
    respx.get("https://site.example/go").respond(302, headers={"location": "http://127.0.0.1/"})

    error = await fetch_error(config, "https://site.example/go")

    assert error.reason == "blocked_url"


@respx.mock
async def test_redirect_to_host_resolving_privately_is_blocked(config: CrawlConfig) -> None:
    respx.get("https://site.example/go").respond(
        302, headers={"location": "https://internal.corp.example/"}
    )
    resolver = make_resolver({"internal.corp.example": ["10.0.0.7"]})

    async with Fetcher(config, resolver) as fetcher:
        with pytest.raises(FetchError) as excinfo:
            await fetcher.fetch("https://site.example/go")
    assert excinfo.value.reason == "blocked_url"


@respx.mock
async def test_redirect_leaving_the_site_is_rejected_when_scoped(config: CrawlConfig) -> None:
    respx.get("https://site.example/out").respond(
        301, headers={"location": "https://other.example/"}
    )

    error = await fetch_error(config, "https://site.example/out", scope_host="site.example")

    assert error.reason == "out_of_scope_redirect"


@respx.mock
async def test_redirect_loop_and_too_many_redirects(config: CrawlConfig) -> None:
    respx.get("https://site.example/a").respond(301, headers={"location": "/b"})
    respx.get("https://site.example/b").respond(301, headers={"location": "/a"})
    for i in range(10):
        respx.get(f"https://site.example/r{i}").respond(301, headers={"location": f"/r{i + 1}"})

    assert (await fetch_error(config, "https://site.example/a")).reason == "too_many_redirects"
    assert (await fetch_error(config, "https://site.example/r0")).reason == "too_many_redirects"


@respx.mock
async def test_invalid_redirect_target(config: CrawlConfig) -> None:
    respx.get("https://site.example/x").respond(301, headers={"location": "mailto:a@b.example"})

    assert (await fetch_error(config, "https://site.example/x")).reason == "fetch_error"


@respx.mock
async def test_http_errors_carry_status_code(config: CrawlConfig) -> None:
    respx.get("https://site.example/missing").respond(404)

    error = await fetch_error(config, "https://site.example/missing")

    assert error.reason == "http_error"
    assert error.status_code == 404


@respx.mock
async def test_non_html_is_rejected_only_when_html_only(config: CrawlConfig) -> None:
    respx.get("https://site.example/data").respond(200, json={"a": 1})

    assert (await fetch_error(config, "https://site.example/data")).reason == "non_html"
    result = await fetch(config, "https://site.example/data", html_only=False)
    assert result.content_type == "application/json"


@respx.mock
async def test_declared_size_over_limit_is_rejected(config: CrawlConfig) -> None:
    respx.get("https://site.example/big").respond(200, headers=HTML, text="x" * 500)

    error = await fetch_error(config, "https://site.example/big", max_bytes=100)

    assert error.reason == "too_large"


@respx.mock
async def test_streamed_size_over_limit_is_rejected(config: CrawlConfig) -> None:
    async def chunks():
        for _ in range(10):
            yield b"x" * 50

    respx.get("https://site.example/stream").mock(
        return_value=httpx.Response(200, headers=HTML, content=chunks())
    )

    error = await fetch_error(config, "https://site.example/stream", max_bytes=100)

    assert error.reason == "too_large"


@respx.mock
@pytest.mark.parametrize(
    ("exc", "reason"),
    [(httpx.ReadTimeout("slow"), "timeout"), (httpx.ConnectError("refused"), "fetch_error")],
)
async def test_network_errors(config: CrawlConfig, exc: Exception, reason: str) -> None:
    respx.get("https://site.example/").mock(side_effect=exc)

    assert (await fetch_error(config, "https://site.example/")).reason == reason


async def test_unsafe_start_url_is_rejected_without_network(config: CrawlConfig) -> None:
    assert (await fetch_error(config, "http://localhost/")).reason == "blocked_url"
    assert (await fetch_error(config, "https://nowhere.invalid/")).reason == "unresolvable_host"


def make_result(body: bytes, encoding: str | None) -> FetchResult:
    return FetchResult("u", "u", 200, "text/html", body, encoding, 1)


def test_text_decoding() -> None:
    assert make_result("ক".encode(), "utf-8").text() == "ক"
    latin = '<meta charset="latin-1"><p>caf\xe9</p>'.encode("latin-1")
    assert "café" in make_result(latin, None).text()
    assert make_result(b"plain", None).text() == "plain"
    assert make_result(b"plain", "no-such-codec").text() == "plain"


async def test_throttle_spaces_requests() -> None:
    throttle = Throttle(0.05)
    loop = asyncio.get_running_loop()
    started = loop.time()
    await asyncio.gather(throttle.wait(), throttle.wait(), throttle.wait())
    assert loop.time() - started >= 0.09


async def test_crawl_delay_is_capped_and_never_lowers_the_minimum() -> None:
    config = CrawlConfig(min_delay_s=0.25, max_crawl_delay_s=2.0)
    async with Fetcher(config, make_resolver()) as fetcher:
        fetcher.set_crawl_delay(30)
        assert fetcher._throttle.delay == 2.0
        fetcher.set_crawl_delay(0.1)
        assert fetcher._throttle.delay == 2.0


class FakeStream:
    def __init__(self, addr: object, fail: bool = False) -> None:
        self.addr, self.fail = addr, fail

    def get_extra_info(self, name: str) -> object:
        if self.fail:
            raise RuntimeError("not supported")
        return self.addr if name == "server_addr" else None


def test_peer_address_extraction() -> None:
    assert _peer_address(httpx.Response(200)) is None
    response = httpx.Response(200, extensions={"network_stream": FakeStream(("1.1.1.1", 443))})
    assert _peer_address(response) == ("1.1.1.1", 443)
    failing = httpx.Response(200, extensions={"network_stream": FakeStream(None, fail=True)})
    assert _peer_address(failing) is None
