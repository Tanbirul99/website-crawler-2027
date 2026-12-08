"""End-to-end crawler tests against a mocked mini-site full of traps."""

import asyncio

import httpx
import pytest
import respx

from app.config import CrawlConfig
from app.crawler.engine import CrawlError, crawl
from app.crawler.models import CrawlProgress, CrawlResult
from tests.conftest import link, make_resolver, page, prose

SITE = "https://shop.example"
HTML = {"content-type": "text/html; charset=utf-8"}

ROBOTS = f"""User-agent: *
Disallow: /private

Sitemap: {SITE}/sitemap.xml
"""

SITEMAP = f"""<?xml version="1.0"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{SITE}/</loc><priority>1.0</priority></url>
  <url><loc>{SITE}/about</loc><priority>0.8</priority></url>
  <url><loc>{SITE}/pricing</loc><priority>0.8</priority></url>
  <url><loc>{SITE}/blog/page/7</loc><priority>0.1</priority></url>
  <url><loc>https://elsewhere.example/</loc></url>
</urlset>"""

POST = prose("How our pumps work", 120)


def html(route: respx.Route, body: str) -> None:
    route.respond(200, headers=HTML, text=body)


def mount_minisite(router: respx.MockRouter) -> dict[str, respx.Route]:
    routes: dict[str, respx.Route] = {}

    def add(path: str, body: str) -> None:
        routes[path] = router.get(SITE + path)
        html(routes[path], body)

    router.get(f"{SITE}/robots.txt").respond(200, text=ROBOTS)
    router.get(f"{SITE}/sitemap.xml").respond(200, text=SITEMAP)

    add(
        "/",
        page(
            "Shop Example",
            links=[
                link("/about"),
                link("/about#team"),  # same page as /about
                link("/pricing?utm_source=newsletter"),  # tracking param stripped
                link("/blog"),
                link("/contact"),
                link("/features"),
                link("/old-features"),  # redirects to /features
                link("/private/secret"),  # robots.txt disallows
                link("/files/brochure.pdf"),  # not a page
                link("/login"),  # low-value path
                link("/team", rel="nofollow"),  # nofollow link
                link("https://other.example/"),  # external
                link("mailto:hello@shop.example"),
                link("/news"),  # JSON, not HTML
                link("/loop-a"),  # redirect loop
                link("/go-internal"),  # redirect to a private address
                link("/broken"),  # 404
                link("/hidden"),  # meta noindex
            ],
        ),
    )
    add("/about", page("About us"))
    add("/pricing", page("Pricing"))
    add("/contact", page("Contact", body="Call us at 0123."))
    add("/features", page("Features"))
    add(
        "/blog",
        page(
            "Blog",
            links=[
                link("/blog/post-1"),
                link("/blog/post-2"),
                link("/blog/page/7"),
                link("/tag/pumps"),
                link("deeper/level"),  # relative to /blog/ base below
            ],
            head='<base href="/blog/">',
        ),
    )
    add("/blog/post-1", page("Post one", body=POST))
    add("/blog/post-2", page("Post two", body=POST.replace("pump", "pumps", 1)))
    add("/blog/page/7", page("Blog page 7"))
    add("/tag/pumps", page("Tag pumps"))
    add("/blog/deeper/level", page("Deeper level"))
    add(
        "/hidden",
        page("Hidden", head='<meta name="robots" content="noindex, nofollow">', links=[link("/x")]),
    )

    router.get(f"{SITE}/old-features").respond(301, headers={"location": "/features"})
    router.get(f"{SITE}/news").respond(200, json={"items": []})
    router.get(f"{SITE}/loop-a").respond(301, headers={"location": "/loop-b"})
    router.get(f"{SITE}/loop-b").respond(301, headers={"location": "/loop-a"})
    # In scope (www = apex) but resolves to a private address: the SSRF guard must stop it.
    router.get(f"{SITE}/go-internal").respond(
        302, headers={"location": "https://www.shop.example/admin"}
    )
    router.get(f"{SITE}/broken").respond(404)
    routes["/private/secret"] = router.get(f"{SITE}/private/secret")
    routes["/team"] = router.get(f"{SITE}/team")
    routes["/x"] = router.get(f"{SITE}/x")
    return routes


def paths(result: CrawlResult) -> set[str]:
    return {p.final_url.removeprefix(SITE) or "/" for p in result.pages}


def skips(result: CrawlResult) -> dict[str, str]:
    return {s.url.removeprefix(SITE): s.reason for s in result.skipped}


async def run(config: CrawlConfig, **kwargs) -> CrawlResult:
    resolver = make_resolver({"www.shop.example": ["10.0.0.1"]})
    return await crawl(f"{SITE}/", config, resolver=resolver, **kwargs)


async def test_full_crawl_of_minisite(config: CrawlConfig) -> None:
    progress: list[CrawlProgress] = []
    with respx.mock(assert_all_called=False) as router:
        routes = mount_minisite(router)
        result = await run(config, max_pages=25, max_depth=3, on_progress=progress.append)

    assert paths(result) == {
        "/",
        "/about",
        "/pricing",
        "/contact",
        "/features",
        "/blog",
        "/blog/post-1",
        "/blog/page/7",
        "/tag/pumps",
        "/blog/deeper/level",
    } or paths(result) == {  # post-1 and post-2 race; whichever is first wins
        "/",
        "/about",
        "/pricing",
        "/contact",
        "/features",
        "/blog",
        "/blog/post-2",
        "/blog/page/7",
        "/tag/pumps",
        "/blog/deeper/level",
    }

    reasons = skips(result)
    assert reasons["/private/secret"] == "robots_disallowed"
    assert reasons["/news"] == "non_html"
    assert reasons["/loop-a"] == "too_many_redirects"
    assert reasons["/go-internal"] == "blocked_url"
    assert reasons["/broken"] == "http_error"
    assert reasons["/hidden"] == "noindex"
    assert "duplicate" in {reasons.get("/blog/post-1"), reasons.get("/blog/post-2")}
    assert "duplicate" in {reasons.get("/old-features"), reasons.get("/features")}

    # Never requested: disallowed, nofollow, links on a nofollow page.
    assert not routes["/private/secret"].called
    assert not routes["/team"].called
    assert not routes["/x"].called

    # Priority: key pages come before pagination.
    rank = {p.final_url.removeprefix(SITE) or "/": p.rank for p in result.pages}
    assert rank["/about"] < rank["/blog/page/7"]
    assert rank["/pricing"] < rank["/blog/page/7"]
    assert rank["/"] == 1  # the start page always goes first

    stats = result.stats
    assert stats.robots == "ok"
    assert stats.sitemap_urls == 4  # the off-site sitemap URL is ignored
    assert stats.external_links == 1
    assert stats.duplicates == 2
    assert stats.stopped_reason == "completed"
    assert stats.pages_accepted == len(result.pages) == 10
    assert progress and progress[-1].pages_done == 10

    home = next(p for p in result.pages if p.final_url == f"{SITE}/")
    assert home.title == "Shop Example"
    assert "tracking" not in home.text  # scripts are not part of the text
    assert home.depth == 0


async def test_max_pages_limit(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount_minisite(router)
        result = await run(config, max_pages=3)

    assert len(result.pages) == 3
    assert result.stats.stopped_reason == "max_pages"


async def test_max_depth_zero_crawls_only_the_start_page(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        mount_minisite(router)
        result = await run(config, max_pages=25, max_depth=0)

    assert paths(result) == {"/"}


async def test_time_budget_stops_the_crawl(config: CrawlConfig) -> None:
    config.time_budget_s = 0.3

    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, headers=HTML, text=page("slow"))

    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(404)
        router.get(f"{SITE}/sitemap.xml").respond(404)
        router.get(f"{SITE}/").mock(side_effect=slow)
        result = await run(config)

    assert result.pages == []
    assert result.stats.stopped_reason == "time_budget"
    assert any("time budget" in w for w in result.warnings)


async def test_missing_robots_and_sitemap_allow_crawling(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(404)
        router.get(f"{SITE}/sitemap.xml").respond(404)
        html(router.get(f"{SITE}/"), page("Home"))
        result = await run(config)

    assert paths(result) == {"/"}
    assert result.stats.robots == "missing"
    assert result.warnings == []


async def test_unavailable_robots_means_no_crawl(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(503)
        with pytest.raises(CrawlError) as excinfo:
            await run(config)
    assert excinfo.value.code == "robots_disallowed"


async def test_crawl_delay_is_applied_and_reported(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(200, text="User-agent: *\nCrawl-delay: 5\n")
        router.get(f"{SITE}/sitemap.xml").respond(404)
        html(router.get(f"{SITE}/"), page("Home"))
        result = await run(config)

    assert result.stats.crawl_delay_s == config.max_crawl_delay_s


async def test_bad_sitemaps_become_warnings(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(
            200, text=f"Sitemap: {SITE}/a.xml\nSitemap: {SITE}/b.xml\n"
        )
        router.get(f"{SITE}/a.xml").respond(200, text="<urlset><url>")
        router.get(f"{SITE}/b.xml").respond(500)
        html(router.get(f"{SITE}/"), page("Home"))
        result = await run(config)

    assert len(result.warnings) == 2
    assert paths(result) == {"/"}


async def test_sitemap_index_is_followed(config: CrawlConfig) -> None:
    index = f"<sitemapindex><sitemap><loc>{SITE}/pages.xml</loc></sitemap></sitemapindex>"
    pages_xml = f"<urlset><url><loc>{SITE}/about</loc></url></urlset>"
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(404)
        router.get(f"{SITE}/sitemap.xml").respond(200, text=index)
        router.get(f"{SITE}/pages.xml").respond(200, text=pages_xml)
        html(router.get(f"{SITE}/"), page("Home"))
        html(router.get(f"{SITE}/about"), page("About"))
        result = await run(config)

    assert paths(result) == {"/", "/about"}
    assert result.stats.sitemap_urls == 1


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("not a url", "invalid_url"),
        ("ftp://shop.example/", "invalid_url"),
        ("http://localhost:8000/", "blocked_url"),
        ("https://nowhere.invalid/", "unresolvable_host"),
    ],
)
async def test_unusable_start_urls(config: CrawlConfig, url: str, code: str) -> None:
    with pytest.raises(CrawlError) as excinfo:
        await crawl(url, config, resolver=make_resolver())
    assert excinfo.value.code == code


async def test_unexpected_errors_skip_the_page_but_not_the_crawl(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(404)
        router.get(f"{SITE}/sitemap.xml").respond(404)
        html(router.get(f"{SITE}/"), page("Home", links=[link("/boom")]))
        router.get(f"{SITE}/boom").mock(side_effect=RuntimeError("bug"))
        result = await run(config)

    assert paths(result) == {"/"}
    assert skips(result)["/boom"] == "fetch_error"


async def test_limits_are_clamped(config: CrawlConfig) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{SITE}/robots.txt").respond(404)
        router.get(f"{SITE}/sitemap.xml").respond(404)
        html(router.get(f"{SITE}/"), page("Home"))
        result = await run(config, max_pages=10_000, max_depth=99)

    assert result.stats.pages_accepted == 1
