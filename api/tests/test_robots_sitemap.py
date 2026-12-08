import gzip

import pytest

from app.crawler.robots import RobotsPolicy
from app.crawler.sitemap import SitemapError, maybe_gunzip, parse_sitemap

ROBOTS = """
User-agent: *
Disallow: /private
Crawl-delay: 1.5

User-agent: WebsiteCrawler2027
Disallow: /no-bots-like-us
Allow: /

Sitemap: https://example.com/sitemap.xml
"""


def test_robots_rules_for_our_user_agent() -> None:
    policy = RobotsPolicy.from_text(ROBOTS)
    assert policy.status == "ok"
    assert policy.can_fetch("https://example.com/about")
    assert not policy.can_fetch("https://example.com/no-bots-like-us/x")
    assert policy.sitemaps() == ["https://example.com/sitemap.xml"]


def test_robots_generic_rules_apply_when_no_specific_group() -> None:
    policy = RobotsPolicy.from_text("User-agent: *\nDisallow: /private\nCrawl-delay: 2\n")
    assert not policy.can_fetch("https://example.com/private/page")
    assert policy.can_fetch("https://example.com/public")
    assert policy.crawl_delay() == 2.0


def test_missing_robots_allows_everything() -> None:
    policy = RobotsPolicy.missing()
    assert policy.can_fetch("https://example.com/anything")
    assert policy.crawl_delay() is None
    assert policy.sitemaps() == []


def test_unavailable_robots_disallows_everything() -> None:
    assert not RobotsPolicy.unavailable().can_fetch("https://example.com/")


URLSET = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc> https://example.com/ </loc><priority>1.0</priority></url>
  <url><loc>https://example.com/about</loc><priority>0.8</priority></url>
  <url><loc>https://example.com/odd</loc><priority>high</priority></url>
  <url><loc>https://example.com/big</loc><priority>7</priority></url>
  <url><priority>0.5</priority></url>
</urlset>"""

INDEX = b"""<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap-pages.xml</loc></sitemap>
  <sitemap><loc>https://example.com/sitemap-blog.xml.gz</loc></sitemap>
</sitemapindex>"""


def test_parse_urlset() -> None:
    parsed = parse_sitemap(URLSET, max_bytes=10_000, url_cap=100)
    assert [(e.url, e.priority) for e in parsed.pages] == [
        ("https://example.com/", 1.0),
        ("https://example.com/about", 0.8),
        ("https://example.com/odd", None),
        ("https://example.com/big", 1.0),  # clamped
    ]
    assert parsed.child_sitemaps == []


def test_parse_urlset_respects_url_cap() -> None:
    assert len(parse_sitemap(URLSET, max_bytes=10_000, url_cap=2).pages) == 2


def test_parse_sitemap_index() -> None:
    parsed = parse_sitemap(INDEX, max_bytes=10_000, url_cap=100)
    assert parsed.pages == []
    assert parsed.child_sitemaps == [
        "https://example.com/sitemap-pages.xml",
        "https://example.com/sitemap-blog.xml.gz",
    ]


def test_parse_gzipped_sitemap() -> None:
    parsed = parse_sitemap(gzip.compress(URLSET), max_bytes=10_000, url_cap=100)
    assert len(parsed.pages) == 4


def test_gzip_bomb_is_rejected() -> None:
    bomb = gzip.compress(b"<" + b"a" * 1_000_000 + b">")
    with pytest.raises(SitemapError):
        maybe_gunzip(bomb, max_bytes=10_000)


def test_invalid_gzip_is_rejected() -> None:
    with pytest.raises(SitemapError):
        maybe_gunzip(b"\x1f\x8bnot really gzip", max_bytes=10_000)


def test_oversized_plain_sitemap_is_rejected() -> None:
    with pytest.raises(SitemapError):
        parse_sitemap(URLSET, max_bytes=50, url_cap=100)


def test_invalid_xml_is_rejected() -> None:
    with pytest.raises(SitemapError):
        parse_sitemap(b"<urlset><url>", max_bytes=10_000, url_cap=100)


def test_entity_expansion_is_rejected() -> None:
    billion_laughs = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">
<!ENTITY lol5 "&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;&lol4;">
<!ENTITY lol6 "&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;&lol5;">
<!ENTITY lol7 "&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;&lol6;">
<!ENTITY lol8 "&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;&lol7;">]>
<urlset><url><loc>&lol8;</loc></url></urlset>"""
    with pytest.raises(SitemapError):
        parse_sitemap(billion_laughs, max_bytes=100_000, url_cap=100)
