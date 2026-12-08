"""URL canonicalization, crawl scope and skip rules (docs/ARCHITECTURE.md §4.1)."""

import posixpath
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "gclid",
    "dclid",
    "fbclid",
    "msclkid",
    "yclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "_ga",
    "_gl",
    "igshid",
}
TRACKING_PREFIXES = ("utm_",)

NON_PAGE_EXTENSIONS = {
    # documents and data
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "csv", "json", "xml", "rss", "atom",
    "txt", "rtf", "odt",
    # images
    "png", "jpg", "jpeg", "gif", "webp", "avif", "svg", "ico", "bmp", "tif", "tiff",
    # audio and video
    "mp3", "wav", "ogg", "mp4", "webm", "mov", "avi", "mkv", "m4a",
    # archives and binaries
    "zip", "rar", "7z", "gz", "tgz", "tar", "bz2", "dmg", "exe", "msi", "apk", "iso", "bin",
    # web assets
    "css", "js", "mjs", "map", "woff", "woff2", "ttf", "otf", "eot",
}  # fmt: skip

# Pages that never help describe a website: sessions, carts, admin, feeds.
SKIP_PATH_RE = re.compile(
    r"/(login|log-in|signin|sign-in|signup|sign-up|register|logout|log-out|"
    r"cart|basket|checkout|account|my-account|wp-admin|wp-login\.php|wp-json|"
    r"cdn-cgi|feed|xmlrpc\.php)(/|$)",
    re.IGNORECASE,
)


def normalize_url(url: str, base: str | None = None) -> str | None:
    """Return the canonical form of ``url`` (resolved against ``base``), or None.

    None means "not a crawlable web URL" (mailto:, javascript:, malformed, ...).
    """
    url = url.strip()
    if not url:
        return None
    try:
        absolute = urljoin(base, url) if base else url
        parts = urlsplit(absolute)
        port = parts.port
    except ValueError:
        return None

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        return None
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        return None
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    if ":" in host:  # IPv6 literal
        host = f"[{host}]"
    if port and not (scheme == "http" and port == 80) and not (scheme == "https" and port == 443):
        host = f"{host}:{port}"

    return urlunsplit(
        (scheme, host, _normalize_path(parts.path), _normalize_query(parts.query), "")
    )


def _normalize_path(path: str) -> str:
    """Collapse ``//`` and dot segments.

    A trailing slash is kept: many servers treat ``/docs`` and ``/docs/`` as
    different resources and redirect one to the other, so removing it creates
    redirect loops. Real duplicates are caught by redirect targets and content
    hashes instead.
    """
    if not path:
        return "/"
    path = re.sub(r"/{2,}", "/", path)
    normalized = posixpath.normpath(path)
    if not normalized.startswith("/"):
        normalized = "/" + normalized
    if normalized in {"/", "/."}:
        return "/"
    return normalized + "/" if path.endswith("/") else normalized


def _normalize_query(query: str) -> str:
    if not query:
        return ""
    params = [
        (key, value)
        for key, value in parse_qsl(query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS and not key.lower().startswith(TRACKING_PREFIXES)
    ]
    return urlencode(sorted(params))


def site_key(host: str) -> str:
    """The identity of a site: host without a leading ``www.`` (``www`` = apex)."""
    host = host.lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def in_scope(url: str, root_host: str) -> bool:
    """True when ``url`` belongs to the same site as ``root_host``."""
    host = urlsplit(url).hostname or ""
    return site_key(host) == site_key(root_host)


def skip_reason(url: str) -> str | None:
    """Why a canonical URL should not be crawled at all, or None to crawl it."""
    path = urlsplit(url).path
    last = path.rsplit("/", 1)[-1]
    if "." in last and last.rsplit(".", 1)[-1].lower() in NON_PAGE_EXTENSIONS:
        return "non_page_file"
    if SKIP_PATH_RE.search(path):
        return "low_value_path"
    return None


def path_depth(url: str) -> int:
    """Number of path segments: ``/`` is 0, ``/blog/post`` is 2."""
    return len([segment for segment in urlsplit(url).path.split("/") if segment])
