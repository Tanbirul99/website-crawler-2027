"""Developer KB: page ids, llms.txt format, files, manifest and site tree."""

import json
import re
from datetime import UTC, datetime

import pytest

from app.crawler.models import CrawlResult, CrawlStats, FetchedPage, SkipRecord
from app.extract.content import PageMetadata
from app.extract.kb import (
    assign_page_ids,
    build_kb,
    describe,
    kb_files,
    section_title,
    slugify_url,
    with_title_heading,
)

SITE = "https://shop.example"
NOW = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
BODY = " ".join(["Our pumps lift water from the river to the fields every day."] * 80)


def fetched(
    rank: int,
    path: str,
    title: str,
    markdown: str | None = None,
    description: str = "",
    site_name: str | None = None,
) -> FetchedPage:
    markdown = markdown if markdown is not None else f"Intro for {title}. More text here.\n\n{BODY}"
    return FetchedPage(
        rank=rank,
        url=SITE + path,
        final_url=SITE + path,
        depth=path.count("/") - 1,
        score=1.0,
        status_code=200,
        title=title,
        text=markdown,
        markdown=markdown,
        metadata=PageMetadata(title=title, description=description, lang="en", site_name=site_name),
        extraction="trafilatura",
        word_count=len(markdown.split()),
        content_hash=str(rank),
        links_found=0,
        fetched_at=NOW,
        elapsed_ms=5,
    )


def crawl_result() -> CrawlResult:
    pages = [
        fetched(
            1,
            "/",
            "Shop Example — pumps",
            description="Solar pumps for farms.",
            site_name="Shop Example",
        ),
        fetched(2, "/about/", "About us"),
        fetched(
            3,
            "/docs/install/",
            "Install guide",
            markdown="# Install\n\nRun the [installer](https://x.example/a(b)).\n\n" + BODY,
        ),
        fetched(4, "/docs/faq", "FAQ [beta]", description="Answers."),
        fetched(5, "/blog/2026/solar-tips", "Solar tips"),
        fetched(6, "/search?q=pumps", "Search results"),
    ]
    return CrawlResult(
        start_url=f"{SITE}/",
        site_host="shop.example",
        pages=list(reversed(pages)),  # build_kb orders by rank
        skipped=[SkipRecord(url=f"{SITE}/x.pdf", reason="non_html")],
        warnings=["Sitemap skipped"],
        stats=CrawlStats(pages_accepted=6, fetch_attempts=7),
    )


@pytest.mark.parametrize(
    ("url", "slug"),
    [
        (f"{SITE}/", "index"),
        (f"{SITE}/About-Us/", "about-us"),
        (f"{SITE}/docs/getting_started/intro.html", "docs-getting-started-intro"),
        (f"{SITE}/blog/2026/12/post.php", "blog-2026-12-post"),
        (f"{SITE}/%E0%A6%AC%E0%A6%BE%E0%A6%82%E0%A6%B2%E0%A6%BE/", "page-"),
        (f"{SITE}/?page=2", "q-"),
        (f"{SITE}/search?q=a", "search-"),
        (f"{SITE}/" + "a" * 100, "a" * 60),
    ],
)
def test_slugify_url(url: str, slug: str) -> None:
    result = slugify_url(url)
    assert result.startswith(slug)
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", result)
    assert slugify_url(url) == result  # stable


def test_page_ids_are_unique_and_ordered() -> None:
    ids = assign_page_ids([f"{SITE}/a-b", f"{SITE}/a/b", f"{SITE}/a_b", f"{SITE}/c"])
    assert list(ids.values()) == ["a-b", "a-b-2", "a-b-3", "c"]


def test_describe() -> None:
    assert describe("  Meta   text ", "Body.", "T") == "Meta text"
    assert describe("", "First sentence. Second one.", "T") == "First sentence."
    assert describe("", "", "Title") == "Title"
    long = describe("word " * 100, "", "T")
    assert len(long) <= 200 and long.endswith("…")


def test_with_title_heading() -> None:
    assert with_title_heading("Text", "Title") == "# Title\n\nText"
    assert with_title_heading("# Own H1\n\nText", "Title") == "# Own H1\n\nText"
    assert with_title_heading("## Sub\n\nText", "Title").startswith("# Title\n\n## Sub")


def test_section_title() -> None:
    assert section_title("") == "Main pages"
    assert section_title("getting-started") == "Getting Started"
    assert section_title("api_v2") == "Api V2"


def test_llms_txt_lists_every_page_once_with_a_description() -> None:
    kb = build_kb(crawl_result(), generated_at=NOW)
    text = kb.llms_txt
    lines = text.split("\n")
    assert lines[0] == "# Shop Example"
    assert lines[2] == "> Solar pumps for farms."
    link_lines = [line for line in lines if line.startswith("- [")]
    assert len(link_lines) == len(kb.pages) == 6
    for page in kb.pages:
        matches = [line for line in link_lines if f"]({page.final_url})" in line]
        assert len(matches) == 1, page.final_url
        assert re.fullmatch(r"- \[[^\]]+\]\(\S+\): .+", matches[0])
    assert "- [FAQ (beta)](https://shop.example/docs/faq): Answers." in link_lines
    headings = [line for line in lines if line.startswith("## ")]
    assert headings == ["## Main pages", "## Docs", "## Blog"]
    assert text.index("## Main pages") < text.index("[About us]")


def test_pages_chunks_and_files() -> None:
    kb = build_kb(crawl_result(), generated_at=NOW)
    assert [p.page_id for p in kb.pages] == [
        "index",
        "about",
        "docs-install",
        "docs-faq",
        "blog-2026-solar-tips",
        kb.pages[5].page_id,
    ]
    assert kb.pages[5].page_id.startswith("search-")
    assert kb.pages[0].markdown.startswith("# Shop Example — pumps\n\n")
    assert kb.pages[2].markdown.startswith("# Install\n\n")  # own H1 kept

    assert kb.chunks
    assert {c.page_id for c in kb.chunks} == {p.page_id for p in kb.pages}
    for chunk in kb.chunks:
        assert chunk.chunk_id == f"{chunk.page_id}#{chunk.index}"
        assert chunk.url.startswith(SITE) and chunk.heading_path
        assert 100 <= chunk.tokens <= 700

    files = kb_files(kb)
    assert set(files) == {
        "llms.txt",
        "llms-full.txt",
        "chunks.jsonl",
        "manifest.json",
        "sitemap-tree.json",
        *(f"pages/{p.page_id}.md" for p in kb.pages),
    }
    rows = [json.loads(line) for line in files["chunks.jsonl"].splitlines()]
    assert len(rows) == len(kb.chunks) and rows[0]["chunk_id"] == "index#0"

    about = files["pages/about.md"]
    front, body = about.split("\n---\n", 1)
    assert front.startswith('---\nurl: "https://shop.example/about/"\ntitle: "About us"')
    assert 'fetched_at: "2026-12-08T10:00:00+00:00"' in front
    assert "canonical" not in front  # empty values are left out
    assert body.lstrip().startswith("# About us")

    full = files["llms-full.txt"]
    assert full.startswith("# Shop Example\n\n> Solar pumps for farms.\n")
    assert full.count("\n---\nSource: ") == 6


def test_manifest_and_site_tree() -> None:
    kb = build_kb(crawl_result(), generated_at=NOW)
    manifest = kb.manifest
    assert manifest["generator"]["name"] == "Website Crawler 2027"
    assert manifest["generated_at"] == "2026-12-08T10:00:00+00:00"
    assert manifest["site"]["title"] == "Shop Example"
    assert manifest["stats"]["chunks"] == len(kb.chunks)
    assert [p["file"] for p in manifest["pages"]][:2] == ["pages/index.md", "pages/about.md"]
    assert sum(p["chunks"] for p in manifest["pages"]) == len(kb.chunks)
    assert manifest["skipped"] == [{"url": f"{SITE}/x.pdf", "reason": "non_html", "detail": ""}]
    json.dumps(manifest)  # serializable

    tree = kb.sitemap_tree
    assert tree["name"] == "shop.example" and tree["page_id"] == "index"
    children = {c["name"]: c for c in tree["children"]}
    assert set(children) == {"about", "blog", "docs", "search"}
    docs = {c["name"]: c for c in children["docs"]["children"]}
    assert docs["install"]["page_id"] == "docs-install"
    assert children["docs"]["page_id"] is None  # folder without its own page
    assert children["search"]["children"][0]["name"] == "?q=pumps"


def test_empty_crawl_builds_an_empty_kb() -> None:
    result = CrawlResult(
        start_url=f"{SITE}/",
        site_host="shop.example",
        pages=[],
        skipped=[],
        warnings=[],
        stats=CrawlStats(),
    )
    kb = build_kb(result)
    assert kb.pages == [] and kb.chunks == []
    assert kb.site.title == "shop.example"
    assert kb.llms_txt.startswith("# shop.example\n")


def test_site_suffix_and_clean_title() -> None:
    from app.extract.kb import clean_title, site_suffix

    titles = ["FastAPI - FastAPI", "Tutorial - User Guide - FastAPI", "Features - FastAPI", "Help"]
    suffix = site_suffix(titles)
    assert suffix == "FastAPI"
    assert [clean_title(t, suffix) for t in titles] == [
        "FastAPI",
        "Tutorial - User Guide",
        "Features",
        "Help",
    ]
    assert site_suffix(["About | Shop", "Pricing"]) is None  # one title is not a pattern
    assert site_suffix([]) is None
    assert clean_title("Shop", "Shop") == "Shop"
    assert clean_title("Nodi Health — clinic visits", None) == "Nodi Health — clinic visits"


def test_repeated_meta_description_is_replaced_by_page_text() -> None:
    result = crawl_result()
    for page in result.pages:
        page.metadata.description = "The official home of Shop Example."
    kb = build_kb(result, generated_at=NOW)
    by_id = {p.page_id: p for p in kb.pages}
    assert by_id["index"].description == "The official home of Shop Example."
    assert by_id["about"].description == "Intro for About us."
    assert kb.site.description == "The official home of Shop Example."


def test_site_title_falls_back_to_common_title_suffix() -> None:
    result = crawl_result()
    for page in result.pages:
        page.metadata.site_name = None
        page.title = f"{page.title} | Shop Co"
    kb = build_kb(result, generated_at=NOW)
    assert kb.site.title == "Shop Co"
    assert kb.pages[1].title == "About us"
