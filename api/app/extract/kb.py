"""Build the Developer Knowledge Base from a finished crawl (ARCHITECTURE §4.2).

Files (all text, so the browser can zip them without a server-side store):

- ``pages/<page_id>.md``: one page's Markdown with YAML front matter
- ``llms.txt``: site title, summary and a sectioned link list (llmstxt.org)
- ``llms-full.txt``: every page's Markdown in one file
- ``chunks.jsonl``: heading-aware chunks for RAG, one JSON object per line
- ``manifest.json``: site info, page list, crawl stats, generator version
- ``sitemap-tree.json``: the URL path hierarchy of the accepted pages
"""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote, urlsplit

from app import __version__
from app.config import REPO_URL, USER_AGENT_TOKEN, ChunkConfig
from app.crawler.frontier import section_of
from app.crawler.models import CrawlResult, FetchedPage
from app.extract.chunker import chunk_markdown
from app.models import Chunk, DeveloperKB, ExtractedPage, SiteInfo

GENERATOR = "Website Crawler 2027"
MAX_SLUG_CHARS = 60
MAX_DESCRIPTION_CHARS = 200
MAIN_SECTION = "Main pages"

_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")
_PAGE_EXTENSION_RE = re.compile(r"\.(html?|php|aspx?|jsp)$", re.IGNORECASE)
_SENTENCE_END_RE = re.compile(r"(?<=[.!?।])\s")
_H1_RE = re.compile(r"^#\s+\S")
_TITLE_SEP_RE = re.compile(r"\s+[-|–—·•]\s+")


def build_kb(
    crawl: CrawlResult,
    chunk_config: ChunkConfig | None = None,
    *,
    generated_at: datetime | None = None,
) -> DeveloperKB:
    generated_at = generated_at or datetime.now(UTC)
    ordered = sorted(crawl.pages, key=lambda p: p.rank)
    ids = assign_page_ids([p.final_url for p in ordered])
    suffix = site_suffix([p.title for p in ordered])
    # A meta description repeated across pages describes the site, not the page.
    repeated = Counter(" ".join(p.metadata.description.split()) for p in ordered)
    seen: set[str] = set()
    pages = []
    for page in ordered:
        meta_description = " ".join(page.metadata.description.split())
        own = repeated[meta_description] == 1 or meta_description not in seen
        seen.add(meta_description)
        pages.append(
            _extracted_page(page, ids[page.final_url], suffix, meta_description if own else "")
        )

    chunks: list[Chunk] = []
    for page in pages:
        for index, piece in enumerate(chunk_markdown(page.markdown, chunk_config, root=page.title)):
            chunks.append(
                Chunk(
                    chunk_id=f"{page.page_id}#{index}",
                    page_id=page.page_id,
                    index=index,
                    url=page.final_url,
                    title=page.title,
                    heading_path=piece.heading_path,
                    text=piece.text,
                    tokens=piece.tokens,
                )
            )

    site = _site_info(crawl, ordered, pages, suffix)
    return DeveloperKB(
        site=site,
        generated_at=generated_at,
        pages=pages,
        chunks=chunks,
        llms_txt=render_llms_txt(site, pages),
        llms_full_txt=render_llms_full_txt(site, pages),
        manifest=_manifest(crawl, site, pages, chunks, generated_at),
        sitemap_tree=build_sitemap_tree(crawl.site_host, pages),
    )


def kb_files(kb: DeveloperKB) -> dict[str, str]:
    """Every KB file by its path inside the ZIP / output folder."""
    files = {
        "llms.txt": kb.llms_txt,
        "llms-full.txt": kb.llms_full_txt,
        "chunks.jsonl": "".join(
            json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n" for chunk in kb.chunks
        ),
        "manifest.json": json.dumps(kb.manifest, ensure_ascii=False, indent=2) + "\n",
        "sitemap-tree.json": json.dumps(kb.sitemap_tree, ensure_ascii=False, indent=2) + "\n",
    }
    for page in kb.pages:
        files[f"pages/{page.page_id}.md"] = render_page_file(page)
    return files


# --- pages -----------------------------------------------------------------------


def slugify_url(url: str) -> str:
    """A readable, file-name-safe id from the URL path (``/docs/intro/`` → ``docs-intro``)."""
    parts = urlsplit(url)
    path = _PAGE_EXTENSION_RE.sub("", unquote(parts.path))
    slug = _SLUG_STRIP_RE.sub("-", path.lower()).strip("-")[:MAX_SLUG_CHARS].strip("-")
    if parts.query:
        digest = hashlib.sha1(parts.query.encode(), usedforsecurity=False).hexdigest()[:6]
        slug = f"{slug}-{digest}" if slug else f"q-{digest}"
    if not slug:
        if parts.path.strip("/"):  # non-Latin path, e.g. Bangla: keep it unique but ASCII
            digest = hashlib.sha1(parts.path.encode(), usedforsecurity=False).hexdigest()[:8]
            return f"page-{digest}"
        return "index"
    return slug


def assign_page_ids(urls: list[str]) -> dict[str, str]:
    """Unique ids in the given order; a clash gets ``-2``, ``-3``, ..."""
    ids: dict[str, str] = {}
    used: set[str] = set()
    for url in urls:
        base = slugify_url(url)
        candidate, n = base, 1
        while candidate in used:
            n += 1
            candidate = f"{base}-{n}"
        used.add(candidate)
        ids[url] = candidate
    return ids


def split_title(title: str) -> list[str]:
    return [part.strip() for part in _TITLE_SEP_RE.split(title) if part.strip()]


def site_suffix(titles: list[str]) -> str | None:
    """The site name many titles end with ("Install - FastAPI" → "FastAPI")."""
    endings = Counter(parts[-1] for t in titles if len(parts := split_title(t)) > 1)
    if not endings:
        return None
    suffix, count = endings.most_common(1)[0]
    return suffix if count >= 2 and count * 2 >= len(titles) else None


def clean_title(title: str, suffix: str | None) -> str:
    """Drop the repeated site-name suffix and a doubled name ("FastAPI - FastAPI")."""
    title = " ".join(title.split())
    parts = split_title(title)
    if len(parts) > 1 and len(set(parts)) == 1:
        return parts[0]
    if suffix and len(parts) > 1 and parts[-1] == suffix:
        return title[: title.rfind(suffix)].rstrip(" -|–—·•") or title
    return title


def _extracted_page(
    page: FetchedPage, page_id: str, suffix: str | None, meta_description: str
) -> ExtractedPage:
    meta = page.metadata
    title = clean_title(page.title or meta.title or page.final_url, suffix)
    return ExtractedPage(
        page_id=page_id,
        url=page.url,
        final_url=page.final_url,
        title=title,
        description=describe(meta_description, page.text, title),
        lang=meta.lang,
        canonical=meta.canonical,
        published=meta.published,
        modified=meta.modified,
        rank=page.rank,
        depth=page.depth,
        word_count=page.word_count,
        extraction=page.extraction,
        fetched_at=page.fetched_at,
        markdown=with_title_heading(page.markdown, title),
    )


def describe(meta_description: str, text: str, title: str) -> str:
    """One line: the meta description, else the first sentence, else the title."""
    candidate = " ".join(meta_description.split())
    if not candidate:
        first = " ".join(text.split())
        candidate = _SENTENCE_END_RE.split(first, maxsplit=1)[0] if first else ""
    candidate = candidate or title
    if len(candidate) > MAX_DESCRIPTION_CHARS:
        candidate = candidate[: MAX_DESCRIPTION_CHARS - 1].rsplit(" ", 1)[0] + "…"
    return candidate


def with_title_heading(markdown: str, title: str) -> str:
    """Start the page with ``# Title`` unless it already opens with a level-1 heading."""
    if _H1_RE.match(markdown.lstrip()):
        return markdown
    return f"# {title}\n\n{markdown}".strip()


def render_page_file(page: ExtractedPage) -> str:
    front = {
        "url": page.final_url,
        "title": page.title,
        "description": page.description,
        "lang": page.lang,
        "canonical": page.canonical,
        "published": page.published,
        "modified": page.modified,
        "word_count": page.word_count,
        "extraction": page.extraction,
        "fetched_at": page.fetched_at.isoformat(timespec="seconds"),
    }
    lines = ["---"]
    for key, value in front.items():
        if value is None:
            continue
        # JSON strings and numbers are valid YAML scalars and need no extra escaping rules.
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines += ["---", "", page.markdown, ""]
    return "\n".join(lines)


# --- site-level files --------------------------------------------------------------


def _site_info(
    crawl: CrawlResult,
    ordered: list[FetchedPage],
    pages: list[ExtractedPage],
    suffix: str | None,
) -> SiteInfo:
    home_index = next(
        (
            i
            for i, p in enumerate(ordered)
            if p.final_url == crawl.start_url or p.url == crawl.start_url
        ),
        0,
    )
    if not ordered:
        return SiteInfo(
            start_url=crawl.start_url, host=crawl.site_host, title=crawl.site_host, description=""
        )
    home_raw, home = ordered[home_index], pages[home_index]
    title = home_raw.metadata.site_name or suffix or home.title or crawl.site_host
    return SiteInfo(
        start_url=crawl.start_url,
        host=crawl.site_host,
        title=" ".join(title.split()),
        description=home.description,
        lang=home.lang,
    )


def _link(title: str, url: str) -> str:
    label = title.replace("[", "(").replace("]", ")")
    return f"[{label}]({url.replace(' ', '%20').replace(')', '%29')})"


def section_title(key: str) -> str:
    if not key:
        return MAIN_SECTION
    words = unquote(key).replace("-", " ").replace("_", " ").split()
    return " ".join(w[:1].upper() + w[1:] for w in words) or MAIN_SECTION


def render_llms_txt(site: SiteInfo, pages: list[ExtractedPage]) -> str:
    sections: dict[str, list[ExtractedPage]] = {"": []}
    for page in pages:
        sections.setdefault(section_of(page.final_url), []).append(page)

    lines = [f"# {site.title}", ""]
    if site.description:
        lines += [f"> {site.description}", ""]
    lines += [
        f"Knowledge base of {len(pages)} pages from {site.host}, generated by "
        f"{GENERATOR} ({REPO_URL}). Each page is also available as Markdown in pages/.",
        "",
    ]
    for key, members in sections.items():
        if not members:
            continue
        lines += [f"## {section_title(key)}", ""]
        lines += [f"- {_link(p.title, p.final_url)}: {p.description}" for p in members]
        lines.append("")
    return "\n".join(lines)


def render_llms_full_txt(site: SiteInfo, pages: list[ExtractedPage]) -> str:
    parts = [f"# {site.title}\n"]
    if site.description:
        parts.append(f"> {site.description}\n")
    for page in pages:
        parts.append(f"---\nSource: {page.final_url}\n\n{page.markdown}\n")
    return "\n".join(parts)


def _manifest(
    crawl: CrawlResult,
    site: SiteInfo,
    pages: list[ExtractedPage],
    chunks: list[Chunk],
    generated_at: datetime,
) -> dict[str, Any]:
    chunk_counts: dict[str, int] = {}
    for chunk in chunks:
        chunk_counts[chunk.page_id] = chunk_counts.get(chunk.page_id, 0) + 1
    return {
        "generator": {
            "name": GENERATOR,
            "version": __version__,
            "url": REPO_URL,
            "user_agent": USER_AGENT_TOKEN,
        },
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "site": site.model_dump(),
        "stats": {
            **crawl.stats.model_dump(),
            "chunks": len(chunks),
            "words": sum(p.word_count for p in pages),
        },
        "pages": [
            {
                "page_id": p.page_id,
                "file": f"pages/{p.page_id}.md",
                "url": p.final_url,
                "title": p.title,
                "description": p.description,
                "rank": p.rank,
                "depth": p.depth,
                "word_count": p.word_count,
                "chunks": chunk_counts.get(p.page_id, 0),
                "extraction": p.extraction,
            }
            for p in pages
        ],
        "skipped": [s.model_dump() for s in crawl.skipped],
        "warnings": list(crawl.warnings),
    }


def build_sitemap_tree(host: str, pages: list[ExtractedPage]) -> dict[str, Any]:
    """Nested ``{name, path, page_id, title, children}`` nodes, children sorted by path."""
    root: dict[str, Any] = {
        "name": host,
        "path": "/",
        "page_id": None,
        "title": None,
        "children": {},
    }
    for page in pages:
        parts = urlsplit(page.final_url)
        node = root
        path = ""
        for segment in [s for s in parts.path.split("/") if s]:
            path += f"/{segment}"
            node = node["children"].setdefault(
                segment,
                {
                    "name": unquote(segment),
                    "path": path,
                    "page_id": None,
                    "title": None,
                    "children": {},
                },
            )
        if parts.query or node["page_id"] is not None:
            name = f"?{parts.query}" if parts.query else page.page_id
            node = node["children"].setdefault(
                name,
                {
                    "name": name,
                    "path": f"{parts.path}?{parts.query}",
                    "page_id": None,
                    "title": None,
                    "children": {},
                },
            )
        node["page_id"] = page.page_id
        node["title"] = page.title

    def finish(node: dict[str, Any]) -> dict[str, Any]:
        children = sorted(node["children"].values(), key=lambda child: child["path"])
        return {**node, "children": [finish(child) for child in children]}

    return finish(root)
