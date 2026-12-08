"""Server-Side Request Forgery (SSRF) protection.

The API fetches URLs chosen by anonymous visitors, so every URL (including
every redirect hop) must point at the public internet. Three layers:

1. ``check_url_syntax``: scheme, port, credentials, IP literals, local names.
2. ``check_host``: resolve the hostname and require every address to be public.
3. ``check_peer_address``: after connecting, verify the address we actually
   reached. This catches DNS rebinding between step 2 and the connection.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import SplitResult, urlsplit

Resolver = Callable[[str, int], Awaitable[list[str]]]

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443}
LOCAL_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}
LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")


class UrlRejectedError(Exception):
    """A URL that must not be fetched. ``code`` is part of the public API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def is_public_ip(address: str) -> bool:
    """True only for globally routable unicast addresses."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_url_syntax(url: str) -> SplitResult:
    """Reject URLs that are unsafe before any network access."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError as exc:
        raise UrlRejectedError("invalid_url", f"Malformed URL: {exc}") from exc

    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise UrlRejectedError("invalid_url", "Only http and https URLs are supported.")
    host = (parts.hostname or "").rstrip(".")
    if not host:
        raise UrlRejectedError("invalid_url", "The URL has no host name.")
    if parts.username is not None or parts.password is not None:
        raise UrlRejectedError("blocked_url", "URLs with credentials are not allowed.")
    if port not in ALLOWED_PORTS:
        raise UrlRejectedError("blocked_url", "Only the default ports 80 and 443 are allowed.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise UrlRejectedError("blocked_url", "IP addresses are not allowed; use a domain name.")
    if host in LOCAL_HOSTNAMES or host.endswith(LOCAL_SUFFIXES) or "." not in host:
        raise UrlRejectedError("blocked_url", "Local and internal host names are not allowed.")
    return parts


async def system_resolver(host: str, port: int) -> list[str]:
    """Resolve with the operating system's resolver (non-blocking)."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


async def check_host(host: str, port: int, resolver: Resolver = system_resolver) -> list[str]:
    """Resolve ``host`` and require every returned address to be public."""
    try:
        addresses = await resolver(host, port)
    except (OSError, UnicodeError) as exc:
        raise UrlRejectedError("unresolvable_host", f"Could not resolve {host}.") from exc
    if not addresses:
        raise UrlRejectedError("unresolvable_host", f"Could not resolve {host}.")
    if not all(is_public_ip(address) for address in addresses):
        raise UrlRejectedError("blocked_url", f"{host} resolves to a private or reserved address.")
    return addresses


async def check_url(url: str, resolver: Resolver = system_resolver) -> SplitResult:
    """Full pre-connection check: syntax plus DNS."""
    parts = check_url_syntax(url)
    port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    await check_host((parts.hostname or "").rstrip("."), port, resolver)
    return parts


def check_peer_address(peer: object) -> None:
    """Verify the socket address we connected to (``server_addr`` from httpcore).

    ``peer`` is usually a ``(host, port)`` tuple; anything else is ignored
    because the transport did not report it (for example in tests).
    """
    if isinstance(peer, tuple) and peer and isinstance(peer[0], str):
        if not is_public_ip(peer[0]):
            raise UrlRejectedError("blocked_url", "Connection reached a private address.")
