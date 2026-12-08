"""Lightweight HTML reading for the crawler: title, plain text, links, meta robots.

Phase 3 replaces the plain text with proper main-content extraction; the
crawler only needs enough text to detect duplicates.
"""

from dataclasses import dataclass, field

from selectolax.lexbor import LexborHTMLParser

NOISE_TAGS = "script, style, noscript, template, svg, iframe"


@dataclass
class ParsedPage:
    title: str = ""
    text: str = ""
    links: list[tuple[str, bool]] = field(default_factory=list)  # (href, rel=nofollow)
    base_href: str | None = None
    noindex: bool = False
    nofollow: bool = False


def parse_html(html: str) -> ParsedPage:
    tree = LexborHTMLParser(html)
    page = ParsedPage()

    title = tree.css_first("title")
    if title is not None:
        page.title = " ".join(title.text(strip=True).split())

    base = tree.css_first("base[href]")
    if base is not None:
        page.base_href = (base.attributes.get("href") or "").strip() or None

    for meta in tree.css("meta[name]"):
        name = (meta.attributes.get("name") or "").lower()
        if name in {"robots", "websitecrawler2027"}:
            directives = {
                d.strip() for d in (meta.attributes.get("content") or "").lower().split(",")
            }
            page.noindex |= bool(directives & {"noindex", "none"})
            page.nofollow |= bool(directives & {"nofollow", "none"})

    for anchor in tree.css("a[href]"):
        href = (anchor.attributes.get("href") or "").strip()
        if href:
            rel = (anchor.attributes.get("rel") or "").lower().split()
            page.links.append((href, "nofollow" in rel))

    for node in tree.css(NOISE_TAGS):
        node.decompose()
    body = tree.body
    if body is not None:
        page.text = " ".join(body.text(separator=" ", strip=True).split())
    return page
