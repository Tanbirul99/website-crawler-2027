import pytest

from app.crawler.normalize import in_scope, normalize_url, path_depth, site_key, skip_reason


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # scheme and host are lowercased, root gets a slash
        ("HTTPS://Example.COM", "https://example.com/"),
        # default ports dropped, others kept
        ("http://example.com:80/a", "http://example.com/a"),
        ("https://example.com:443/a", "https://example.com/a"),
        ("https://example.com:8443/a", "https://example.com:8443/a"),
        # fragment removed
        ("https://example.com/about#team", "https://example.com/about"),
        # trailing slash kept: /docs and /docs/ can be different resources
        ("https://example.com/about/", "https://example.com/about/"),
        ("https://example.com/about", "https://example.com/about"),
        ("https://example.com/a/./b/", "https://example.com/a/b/"),
        # duplicate slashes collapsed, dot segments resolved
        ("https://example.com//a///b/./c/../d", "https://example.com/a/b/d"),
        # tracking parameters removed, remaining ones sorted
        ("https://example.com/p?utm_source=x&b=2&a=1&fbclid=z", "https://example.com/p?a=1&b=2"),
        ("https://example.com/p?UTM_Medium=x&gclid=1", "https://example.com/p"),
        # blank values kept
        ("https://example.com/p?q=", "https://example.com/p?q="),
        # IDNA host
        ("https://bücher.example/", "https://xn--bcher-kva.example/"),
        # trailing dot on host
        ("https://example.com./x", "https://example.com/x"),
    ],
)
def test_normalize_url(raw: str, expected: str) -> None:
    assert normalize_url(raw) == expected


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("/pricing", "https://example.com/pricing"),
        ("team", "https://example.com/about/team"),
        ("../contact", "https://example.com/contact"),
        ("//cdn.example.com/x", "https://cdn.example.com/x"),
        ("?page=2", "https://example.com/about/?page=2"),
    ],
)
def test_relative_urls_resolve_against_base(href: str, expected: str) -> None:
    assert normalize_url(href, base="https://example.com/about/") == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "mailto:hi@example.com",
        "tel:+880123",
        "javascript:void(0)",
        "ftp://example.com/",
        "http:///nohost",
        "http://example.com:notaport/",
    ],
)
def test_non_web_urls_return_none(raw: str) -> None:
    assert normalize_url(raw) is None


def test_ipv6_literal_is_kept_bracketed() -> None:
    assert normalize_url("http://[2606:4700::1]:8080/a") == "http://[2606:4700::1]:8080/a"


def test_site_key_treats_www_as_apex() -> None:
    assert site_key("WWW.Example.com.") == "example.com"
    assert site_key("blog.example.com") == "blog.example.com"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.com/a", True),
        ("https://www.example.com/a", True),
        ("http://EXAMPLE.com/a", True),
        ("https://blog.example.com/a", False),
        ("https://example.org/a", False),
    ],
)
def test_in_scope(url: str, expected: bool) -> None:
    assert in_scope(url, "www.example.com") is expected


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://example.com/files/brochure.pdf", "non_page_file"),
        ("https://example.com/img/logo.PNG", "non_page_file"),
        ("https://example.com/login", "low_value_path"),
        ("https://example.com/en/sign-in/", "low_value_path"),
        ("https://example.com/cart", "low_value_path"),
        ("https://example.com/wp-admin/edit.php", "low_value_path"),
        ("https://example.com/feed", "low_value_path"),
    ],
)
def test_skip_reason(url: str, reason: str) -> None:
    assert skip_reason(url) == reason


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/",
        "https://example.com/about",
        "https://example.com/blog/v2.0-release",  # dot, but not a file extension we skip
        "https://example.com/page.html",
        "https://example.com/catalogue",  # contains "cat" but is not "cart"
    ],
)
def test_pages_are_not_skipped(url: str) -> None:
    assert skip_reason(url) is None


@pytest.mark.parametrize(
    ("url", "depth"),
    [("https://example.com/", 0), ("https://example.com/a", 1), ("https://example.com/a/b/c", 3)],
)
def test_path_depth(url: str, depth: int) -> None:
    assert path_depth(url) == depth
