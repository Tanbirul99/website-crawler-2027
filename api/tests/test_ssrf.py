import pytest

from app.security.ssrf import (
    UrlRejectedError,
    check_host,
    check_peer_address,
    check_url,
    check_url_syntax,
    is_public_ip,
    system_resolver,
)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",
        "224.0.0.1",  # multicast
        "255.255.255.255",
        "::1",
        "fe80::1%eth0",
        "fc00::1",
        "::ffff:127.0.0.1",  # IPv4-mapped loopback
        "not-an-ip",
    ],
)
def test_non_public_addresses_are_rejected(address: str) -> None:
    assert not is_public_ip(address)


@pytest.mark.parametrize("address", ["93.184.216.34", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(address: str) -> None:
    assert is_public_ip(address)


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("ftp://example.com/file", "invalid_url"),
        ("javascript:alert(1)", "invalid_url"),
        ("https:///path-only", "invalid_url"),
        ("http://example.com:99999/", "invalid_url"),
        ("https://user:pass@example.com/", "blocked_url"),
        ("https://example.com:8080/", "blocked_url"),
        ("http://127.0.0.1/", "blocked_url"),
        ("http://[::1]/", "blocked_url"),
        ("http://2130706433/", "blocked_url"),  # dotless host
        ("http://localhost/", "blocked_url"),
        ("http://printer.local/", "blocked_url"),
        ("http://intranet/", "blocked_url"),
    ],
)
def test_unsafe_url_syntax_is_rejected(url: str, code: str) -> None:
    with pytest.raises(UrlRejectedError) as excinfo:
        check_url_syntax(url)
    assert excinfo.value.code == code


@pytest.mark.parametrize(
    "url",
    ["https://example.com", "http://example.com:80/a?b=c", "https://sub.example.co.uk:443/"],
)
def test_safe_url_syntax_is_accepted(url: str) -> None:
    assert check_url_syntax(url).hostname


def fake_resolver(table: dict[str, list[str]]):
    async def resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("NXDOMAIN")
        return table[host]

    return resolve


async def test_host_resolving_to_public_address_passes() -> None:
    resolver = fake_resolver({"example.com": ["93.184.216.34"]})
    assert await check_host("example.com", 443, resolver) == ["93.184.216.34"]


@pytest.mark.parametrize(
    "addresses",
    [["10.0.0.5"], ["93.184.216.34", "127.0.0.1"], ["169.254.169.254"]],
)
async def test_host_resolving_to_any_private_address_is_blocked(addresses: list[str]) -> None:
    resolver = fake_resolver({"evil.example": addresses})
    with pytest.raises(UrlRejectedError) as excinfo:
        await check_host("evil.example", 443, resolver)
    assert excinfo.value.code == "blocked_url"


@pytest.mark.parametrize("table", [{}, {"empty.example": []}])
async def test_unresolvable_host(table: dict[str, list[str]]) -> None:
    host = "empty.example" if table else "missing.example"
    with pytest.raises(UrlRejectedError) as excinfo:
        await check_host(host, 443, fake_resolver(table))
    assert excinfo.value.code == "unresolvable_host"


async def test_check_url_combines_syntax_and_dns() -> None:
    resolver = fake_resolver({"example.com": ["93.184.216.34"], "rebind.example": ["10.0.0.1"]})
    assert (await check_url("https://example.com/x", resolver)).hostname == "example.com"
    with pytest.raises(UrlRejectedError):
        await check_url("https://rebind.example/", resolver)


async def test_system_resolver_resolves_localhost_to_loopback() -> None:
    # "localhost" resolves locally on every OS; it must come back as loopback.
    addresses = await system_resolver("localhost", 80)
    assert addresses
    assert not any(is_public_ip(a) for a in addresses)


def test_peer_address_check() -> None:
    check_peer_address(("93.184.216.34", 443))
    check_peer_address(None)  # transport did not report an address
    with pytest.raises(UrlRejectedError):
        check_peer_address(("10.0.0.1", 443))
