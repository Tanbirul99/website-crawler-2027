"""Main-content extraction: HTML → clean Markdown, plain text and page metadata.

trafilatura finds the main content (dropping navigation, footers and
boilerplate) and writes Markdown with headings, links, lists, tables and code
blocks. Two repairs on top of it:

- trafilatura drops text that looks like a share button ("Email", "Print"),
  even inside a table cell; empty cells are refilled from the HTML table.
- On landing pages it often treats the hero section as boilerplate and loses
  most headings; then a simple structural conversion of the page is used.

Metadata comes from explicit tags only (``<title>``, meta, Open Graph,
JSON-LD), never from guesses such as a copyright year.
"""

import json
import re
import warnings
from typing import Any, Literal
from urllib.parse import urljoin

from pydantic import BaseModel, Field
from selectolax.lexbor import LexborHTMLParser

from app.config import ExtractConfig
from app.crawler.dedupe import words

with warnings.catch_warnings():
    # trafilatura imports urllib3's optional SOCKS support; we never download through it.
    warnings.simplefilter("ignore")
    import trafilatura

ExtractionMethod = Literal["trafilatura", "recall", "fallback", "jina"]

FALLBACK_NOISE = "script, style, noscript, template, svg, iframe, nav, footer, form, aside"
INLINE_SKIP = {"script", "style", "noscript", "template", "svg", "img", "button", "select"}
BLOCK_TAGS = (
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "p",
    "li",
    "blockquote",
    "pre",
    "dt",
    "dd",
    "table",
)
MAX_OG_TAGS = 20
MAX_META_CHARS = 500

_BLANK_LINES_RE = re.compile(r"\n{3,}")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_HEADING_LINE_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_FENCE_OPEN_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+", re.MULTILINE)
_QUOTE_RE = re.compile(r"^\s*>\s?", re.MULTILINE)
_FENCE_LINE_RE = re.compile(r"^\s*(?:`{3,}|~{3,}).*$", re.MULTILINE)
_TABLE_RULE_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$", re.MULTILINE)
_EMPHASIS_RE = re.compile(r"(\*\*|__|(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)|`)")
_SPACES_RE = re.compile(r"[ \t ]+")


class PageMetadata(BaseModel):
    title: str = ""
    description: str = ""
    lang: str | None = None
    canonical: str | None = None
    published: str | None = None
    modified: str | None = None
    site_name: str | None = None
    og: dict[str, str] = Field(default_factory=dict)


class ExtractedContent(BaseModel):
    markdown: str
    text: str = Field(description="Plain text derived from the Markdown.")
    word_count: int
    method: ExtractionMethod
    metadata: PageMetadata


def extract_content(html: str, url: str, config: ExtractConfig | None = None) -> ExtractedContent:
    """Extract the main content of one page as Markdown, with its metadata."""
    config = config or ExtractConfig()
    tree = LexborHTMLParser(html)
    metadata = extract_metadata(tree, url)
    tables = _html_tables(tree)

    markdown: str = _trafilatura(html, url, favor_recall=False)
    method: ExtractionMethod = "trafilatura"
    if _word_total(markdown) < config.recall_min_words:
        recall = _trafilatura(html, url, favor_recall=True)
        if _word_total(recall) > _word_total(markdown):
            markdown, method = recall, "recall"

    _strip_noise(tree)
    region = _content_region(tree)
    structured = _structured_markdown(region, url) if region is not None else ""
    if not markdown.strip() or _lost_headings(markdown, region, structured):
        markdown, method = structured or _plain_markdown(region), "fallback"
    return content_from_markdown(_repair_tables(markdown, tables), metadata, method)


def content_from_markdown(
    markdown: str, metadata: PageMetadata, method: ExtractionMethod
) -> ExtractedContent:
    markdown = tidy_markdown(markdown)
    text = markdown_to_text(markdown)
    return ExtractedContent(
        markdown=markdown,
        text=text,
        word_count=len(words(text)),
        method=method,
        metadata=metadata,
    )


def _trafilatura(html: str, url: str, *, favor_recall: bool) -> str:
    try:
        result = trafilatura.extract(
            html,
            url=url,
            output_format="markdown",
            include_tables=True,
            include_links=True,
            include_formatting=True,
            include_images=False,
            include_comments=False,
            favor_recall=favor_recall,
            deduplicate=False,
        )
    except Exception:  # noqa: BLE001 - malformed HTML must not end the crawl
        return ""
    return result or ""


# --- fallback conversion ----------------------------------------------------------


def _strip_noise(tree: LexborHTMLParser) -> None:
    if tree.body is not None:
        for node in tree.body.css(FALLBACK_NOISE):
            node.decompose()


def _content_region(tree: LexborHTMLParser) -> Any:
    """``<main>`` (or ``role=main``) when the page marks exactly one, else the body."""
    for selector in ("main", "[role=main]"):
        candidates = [node for node in tree.css(selector) if node.text(strip=True)]
        if len(candidates) == 1:
            return candidates[0]
    return tree.body


def _structured_markdown(region: Any, url: str) -> str:
    """Headings, paragraphs, lists, quotes, code and tables, in document order."""
    out: list[str] = []
    for node in region.css(", ".join(BLOCK_TAGS)):
        if _has_block_ancestor(node, region):
            continue
        tag = node.tag
        if tag == "pre":
            code = (node.text() or "").strip("\n")
            if code.strip():
                out.append(f"```\n{code}\n```")
            continue
        if tag == "table":
            out.append(_table_markdown(node))
            continue
        text = _inline(node, url)
        if not text:
            continue
        if tag[0] == "h" and tag[1:].isdigit():
            out.append(f"{'#' * int(tag[1:])} {text}")
        elif tag == "li":
            out.append(f"- {text}")
        elif tag == "blockquote":
            out.append(f"> {text}")
        else:
            out.append(text)
    kept = [line for line in out if line]
    return "\n\n".join(line for i, line in enumerate(kept) if i == 0 or line != kept[i - 1])


def _inline(node: Any, url: str) -> str:
    """Text of a block with links, bold and inline code kept as Markdown."""
    parts: list[str] = []
    for child in node.iter(include_text=True):
        tag = child.tag
        if tag == "-text":
            parts.append(child.text_content or "")
        elif tag == "br":
            parts.append(" ")
        elif tag in INLINE_SKIP:
            continue
        else:
            inner = _inline(child, url)
            href = (child.attributes.get("href") or "").strip() if tag == "a" else ""
            if inner and href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
                parts.append(f"[{inner}]({urljoin(url, href)})")
            elif inner and tag in {"strong", "b"}:
                parts.append(f"**{inner}**")
            elif inner and tag == "code":
                parts.append(f"`{inner}`")
            else:
                parts.append(inner)
    return " ".join("".join(parts).split())


def _table_markdown(table: Any) -> str:
    rows = [
        [_cell_text(cell).replace("|", "\\|") for cell in row.css("th, td")]
        for row in table.css("tr")
    ]
    rows = [row for row in rows if any(row)]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return "\n".join(lines)


def _cell_text(cell: Any) -> str:
    return " ".join((cell.text(separator=" ") or "").split())


def _has_block_ancestor(node: Any, region: Any) -> bool:
    parent = node.parent
    stop = region.mem_id  # never compare nodes with == (it serializes both to HTML)
    while parent is not None and parent.tag not in {"body", "html"} and parent.mem_id != stop:
        if parent.tag in BLOCK_TAGS:
            return True
        parent = parent.parent
    return False


def _plain_markdown(region: Any) -> str:
    """Last resort: every line of text as its own paragraph."""
    if region is None:
        return ""
    lines = (" ".join(line.split()) for line in region.text(separator="\n").splitlines())
    return "\n\n".join(line for line in lines if line)


def _lost_headings(markdown: str, region: Any, structured: str) -> bool:
    """trafilatura kept fewer than half of the content's h1-h3 headings (landing pages)."""
    if region is None:
        return False
    headings = {_norm(node.text()) for node in region.css("h1, h2, h3")} - {""}
    if len(headings) < 2:
        return False
    kept = {_norm(m.group(1)) for m in _HEADING_LINE_RE.finditer(markdown)}
    covered = len(headings & kept)
    return covered * 2 < len(headings) and _word_total(structured) >= _word_total(markdown)


def _norm(text: str | None) -> str:
    """Compare headings by their words only (drops "¶" permalinks, icons, punctuation)."""
    return " ".join(words(markdown_to_text(text or "")))


# --- table repair ------------------------------------------------------------------


def _html_tables(tree: LexborHTMLParser) -> list[list[list[str]]]:
    tables = []
    for table in tree.css("table"):
        rows = [[_cell_text(cell) for cell in row.css("th, td")] for row in table.css("tr")]
        tables.append([row for row in rows if row])
    return tables


def _repair_tables(markdown: str, tables: list[list[list[str]]]) -> str:
    """Refill table cells that trafilatura emptied, using the matching HTML table."""
    if not tables:
        return markdown
    lines = markdown.split("\n")
    i = 0
    while i < len(lines):
        if not lines[i].lstrip().startswith("|"):
            i += 1
            continue
        end = i
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            end += 1
        row_indexes = [k for k in range(i, end) if not _TABLE_RULE_RE.fullmatch(lines[k])]
        md_rows = [_split_row(lines[k]) for k in row_indexes]
        source = next((t for t in tables if _table_matches(md_rows, t)), None)
        if source is not None:
            for k, md_row, html_row in zip(row_indexes, md_rows, source, strict=True):
                cells = [
                    md if md.strip() else html.replace("|", "\\|")
                    for md, html in zip(md_row, html_row, strict=True)
                ]
                lines[k] = "| " + " | ".join(c.strip() for c in cells) + " |"
        i = end
    return "\n".join(lines)


def _split_row(line: str) -> list[str]:
    inner = line.strip().removeprefix("|").removesuffix("|")
    return re.split(r"(?<!\\)\|", inner)


def _table_matches(md_rows: list[list[str]], html_rows: list[list[str]]) -> bool:
    if len(md_rows) != len(html_rows) or not any(not c.strip() for r in md_rows for c in r):
        return False
    for md_row, html_row in zip(md_rows, html_rows, strict=True):
        if len(md_row) != len(html_row):
            return False
        for md, html in zip(md_row, html_row, strict=True):
            if md.strip() and _norm(md) != _norm(html):
                return False
    return True


def _word_total(markdown: str) -> int:
    return len(words(markdown_to_text(markdown))) if markdown else 0


# --- Markdown helpers --------------------------------------------------------


def tidy_markdown(markdown: str) -> str:
    """Trim trailing spaces, put blank lines around headings and code blocks,
    and collapse runs of blank lines. Lines inside code blocks are never treated as headings."""
    out: list[str] = []
    fence: str | None = None
    for raw in markdown.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if fence is not None:
            out.append(line)
            stripped = line.strip()
            if stripped.startswith(fence) and set(stripped) == {fence[0]}:
                fence = None
                out.append("")
            continue
        opening = _FENCE_OPEN_RE.match(line)
        if opening or _HEADING_RE.match(line):
            if out and out[-1]:
                out.append("")
            out.append(line)
            if opening:
                fence = opening.group(1)
            else:
                out.append("")
            continue
        out.append(line)
    return _BLANK_LINES_RE.sub("\n\n", "\n".join(out)).strip()


def markdown_to_text(markdown: str) -> str:
    """Readable plain text: Markdown syntax removed, paragraphs kept."""
    text = _FENCE_LINE_RE.sub("", markdown)
    text = _TABLE_RULE_RE.sub("", text)
    text = _IMAGE_RE.sub(r"\1", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _HEADING_RE.sub("", text)
    text = _QUOTE_RE.sub("", text)
    text = _LIST_RE.sub("", text)
    text = _EMPHASIS_RE.sub("", text)
    text = text.replace("|", " ")
    lines = (_SPACES_RE.sub(" ", line).strip() for line in text.split("\n"))
    return _BLANK_LINES_RE.sub("\n\n", "\n".join(lines)).strip()


# --- metadata ------------------------------------------------------------------


def extract_metadata(tree: LexborHTMLParser, url: str) -> PageMetadata:
    meta: dict[str, str] = {}
    og: dict[str, str] = {}
    for node in tree.css("meta[content]"):
        key = (
            (
                node.attributes.get("property")
                or node.attributes.get("name")
                or node.attributes.get("itemprop")
                or ""
            )
            .strip()
            .lower()
        )
        value = _clean(node.attributes.get("content") or "")
        if not key or not value:
            continue
        meta.setdefault(key, value)
        if key.startswith("og:") and len(og) < MAX_OG_TAGS:
            og.setdefault(key, value)

    ld = _json_ld_dates(tree)
    title_node = tree.css_first("title")
    h1 = tree.css_first("h1")
    # <title> first: some sites repeat one og:title on every page.
    title = (
        (_clean(title_node.text()) if title_node is not None else "")
        or meta.get("og:title")
        or (_clean(h1.text()) if h1 is not None else "")
    )

    html_node = tree.css_first("html")
    lang = (html_node.attributes.get("lang") or "").strip() if html_node is not None else ""
    lang = lang or meta.get("content-language", "")

    return PageMetadata(
        title=title,
        description=meta.get("description") or meta.get("og:description") or "",
        lang=lang or None,
        canonical=_canonical(tree, url),
        published=meta.get("article:published_time")
        or meta.get("datepublished")
        or ld.get("datePublished"),
        modified=meta.get("article:modified_time")
        or meta.get("og:updated_time")
        or meta.get("datemodified")
        or ld.get("dateModified"),
        site_name=meta.get("og:site_name"),
        og=og,
    )


def _canonical(tree: LexborHTMLParser, url: str) -> str | None:
    for node in tree.css("link[rel][href]"):
        rel = (node.attributes.get("rel") or "").lower().split()
        href = (node.attributes.get("href") or "").strip()
        if "canonical" in rel and href:
            return urljoin(url, href)
    return None


def _json_ld_dates(tree: LexborHTMLParser) -> dict[str, str]:
    found: dict[str, str] = {}

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key in ("datePublished", "dateModified"):
                if isinstance(value.get(key), str) and key not in found:
                    found[key] = _clean(value[key])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    for node in tree.css('script[type="application/ld+json"]'):
        try:
            walk(json.loads(node.text() or ""))
        except ValueError:
            continue
    return found


def _clean(value: str) -> str:
    return " ".join(value.split())[:MAX_META_CHARS]
