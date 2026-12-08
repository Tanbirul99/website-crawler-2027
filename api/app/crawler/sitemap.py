"""sitemap.xml and sitemap-index parsing.

Parsing is defensive: input is size-capped before parsing, gzip is
decompressed with an output limit (no gzip bombs), and Python's bundled
expat rejects entity-expansion attacks.
"""

import zlib
from dataclasses import dataclass, field
from xml.etree import ElementTree  # noqa: S405 - input is size-capped; expat blocks entity bombs


@dataclass
class SitemapEntry:
    url: str
    priority: float | None = None


@dataclass
class ParsedSitemap:
    pages: list[SitemapEntry] = field(default_factory=list)
    child_sitemaps: list[str] = field(default_factory=list)


class SitemapError(Exception):
    pass


def maybe_gunzip(data: bytes, max_bytes: int) -> bytes:
    """Decompress gzip data (detected by magic bytes) without exceeding ``max_bytes``."""
    if not data.startswith(b"\x1f\x8b"):
        return data
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = decompressor.decompress(data, max_bytes + 1)
    except zlib.error as exc:
        raise SitemapError("Invalid gzip data.") from exc
    if len(out) > max_bytes:
        raise SitemapError("Decompressed sitemap is too large.")
    return out


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_sitemap(data: bytes, max_bytes: int, url_cap: int) -> ParsedSitemap:
    """Parse a ``<urlset>`` or ``<sitemapindex>`` document."""
    data = maybe_gunzip(data, max_bytes)
    if len(data) > max_bytes:
        raise SitemapError("Sitemap is too large.")
    try:
        root = ElementTree.fromstring(data)  # noqa: S314 - see module docstring
    except ElementTree.ParseError as exc:
        raise SitemapError(f"Invalid sitemap XML: {exc}") from exc

    result = ParsedSitemap()
    kind = _local(root.tag)
    for node in root:
        loc = priority = None
        for child in node:
            name = _local(child.tag)
            if name == "loc" and child.text:
                loc = child.text.strip()
            elif name == "priority" and child.text:
                try:
                    priority = min(max(float(child.text.strip()), 0.0), 1.0)
                except ValueError:
                    priority = None
        if not loc:
            continue
        if kind == "sitemapindex":
            result.child_sitemaps.append(loc)
        elif kind == "urlset" and len(result.pages) < url_cap:
            result.pages.append(SitemapEntry(url=loc, priority=priority))
    return result
