"""Extraction tests: golden files for saved fixture pages, plus unit tests.

Regenerate the golden files after an intended change with
``UPDATE_GOLDEN=1 uv run pytest tests/test_extract_content.py`` and review the diff.
"""

import json
import os
from pathlib import Path

import pytest

from app.config import ExtractConfig
from app.extract import content as content_module
from app.extract.content import (
    PageMetadata,
    content_from_markdown,
    extract_content,
    markdown_to_text,
    tidy_markdown,
)

FIXTURES = Path(__file__).parent / "fixtures" / "extract"
GOLDEN_PAGES = ["blog", "docs", "landing", "pricing", "spa_shell", "next_ssr"]
UPDATE = os.environ.get("UPDATE_GOLDEN") == "1"


def load(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text(encoding="utf-8")


def comparable(markdown: str) -> str:
    """Drop blank lines inside code blocks: trafilatura keeps them only some of the time."""
    out, in_code = [], False
    for line in markdown.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        elif in_code and not line.strip():
            continue
        out.append(line)
    return "\n".join(out)


@pytest.mark.parametrize("name", GOLDEN_PAGES)
def test_golden_extraction(name: str) -> None:
    result = extract_content(load(name), f"https://site.example/{name}/")
    meta = {
        "method": result.method,
        "word_count": result.word_count,
        "metadata": result.metadata.model_dump(),
    }
    md_file = FIXTURES / f"{name}.expected.md"
    meta_file = FIXTURES / f"{name}.expected.json"
    if UPDATE:
        md_file.write_text(result.markdown + "\n", encoding="utf-8", newline="\n")
        meta_file.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    expected = md_file.read_text(encoding="utf-8")
    assert comparable(result.markdown + "\n") == comparable(expected)
    assert meta == json.loads(meta_file.read_text(encoding="utf-8"))


def test_blog_keeps_article_and_drops_boilerplate() -> None:
    result = extract_content(load("blog"), "https://greenfield.example/blog/solar/")
    assert result.markdown.startswith("# How we cut solar pump costs by 40%")
    assert "## Train local technicians" in result.markdown
    assert "- A basic tool kit for every technician" in result.markdown
    assert "[write to us](https://greenfield.example/contact/)" in result.markdown
    for noise in ("cookies", "All rights reserved", "Related posts", "Great post"):
        assert noise not in result.markdown
    meta = result.metadata
    assert meta.published == "2026-03-14T09:00:00+06:00"
    assert meta.modified == "2026-04-02"  # from JSON-LD
    assert meta.canonical == "https://greenfield.example/blog/solar-pump-costs/"
    assert meta.site_name == "Greenfield"
    assert meta.og["og:type"] == "article"


def test_docs_keeps_code_and_tables() -> None:
    result = extract_content(load("docs"), "https://docs.tidewater.example/quickstart/")
    assert "```python\nfrom tidewater import Client" in result.markdown
    assert "    print(tide.time, tide.height_m)" in result.markdown  # indentation kept
    assert "| `station` | string | Station id from the station list |" in result.markdown
    assert "Sidebar" not in result.markdown and "Changelog" not in result.markdown


def test_pricing_table_cells_are_complete() -> None:
    # trafilatura drops a cell that only says "Email" (share-button filter); it is refilled.
    result = extract_content(load("pricing"), "https://ledgerly.example/pricing/")
    assert "| Starter | Free | 1 | Email |" in result.markdown
    assert "| Chain | $29 | Unlimited | Phone, 24/7 |" in result.markdown


def test_landing_page_keeps_hero_and_feature_headings() -> None:
    result = extract_content(load("landing"), "https://nodi.example/")
    assert result.method == "fallback"
    assert result.markdown.startswith("# See a doctor without waiting in line")
    assert "### No more queues" in result.markdown
    assert "Log in" not in result.markdown  # navigation removed
    assert result.metadata.lang == "bn"


def test_empty_trafilatura_result_falls_back_to_plain_text(monkeypatch) -> None:
    monkeypatch.setattr(content_module, "_trafilatura", lambda *a, **k: "")
    html = (
        "<html><body><nav>Menu</nav><div>Only a div with words</div>"
        "<span>and a span</span></body></html>"
    )
    result = extract_content(html, "https://x.example/")
    assert result.method == "fallback"
    assert result.markdown == "Only a div with words\n\nand a span"


def test_trafilatura_exception_is_treated_as_no_result(monkeypatch) -> None:
    def boom(*args, **kwargs):
        raise ValueError("bad html")

    monkeypatch.setattr(content_module.trafilatura, "extract", boom)
    result = extract_content(
        "<html><body><p>Hello there friend</p></body></html>", "https://x.example/"
    )
    assert result.method == "fallback"
    assert result.text == "Hello there friend"


def test_short_page_tries_recall_mode() -> None:
    calls = []
    original = content_module._trafilatura

    def spy(html: str, url: str, *, favor_recall: bool) -> str:
        calls.append(favor_recall)
        return original(html, url, favor_recall=favor_recall)

    content_module._trafilatura = spy
    try:
        extract_content(load("next_ssr"), "https://x.example/", ExtractConfig(recall_min_words=500))
    finally:
        content_module._trafilatura = original
    assert calls == [False, True]


def test_metadata_fallbacks() -> None:
    html = (
        '<html><head><meta name="content-language" content="de">'
        '<meta property="og:description" content="OG text">'
        '<link rel="alternate canonical" href="/c">'
        '<script type="application/ld+json">not json</script>'
        '<script type="application/ld+json">{"@graph":[{"datePublished":"2025-01-02"}]}</script>'
        "</head><body><h1>Heading title</h1><p>x</p></body></html>"
    )
    meta = extract_content(html, "https://x.example/a/b").metadata
    assert meta.title == "Heading title"
    assert meta.description == "OG text"
    assert meta.lang == "de"
    assert meta.canonical == "https://x.example/c"
    assert meta.published == "2025-01-02"


def test_markdown_to_text_removes_syntax() -> None:
    markdown = (
        "# Title\n\nSome **bold** and *em* text with [a link](https://x.example) "
        "and `code`.\n\n- item one\n1. item two\n\n> quoted\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n```py\nx = snake_case\n```\n\n![alt text](i.png)"
    )
    text = markdown_to_text(markdown)
    assert text.splitlines()[0] == "Title"
    assert "Some bold and em text with a link and code." in text
    assert "item one" in text and "item two" in text and "quoted" in text
    assert "x = snake_case" in text and "alt text" in text
    for symbol in ("#", "**", "](", "```", "---", "|"):
        assert symbol not in text


def test_tidy_markdown_spaces_headings_but_not_code() -> None:
    raw = "Intro   \n## Heading\ntext\n```\n# not a heading\n\n\n\nkept\n```\nafter\n\n\n\nend"
    assert tidy_markdown(raw) == (
        "Intro\n\n## Heading\n\ntext\n\n```\n# not a heading\n\nkept\n```\n\nafter\n\nend"
    )


def test_content_from_markdown_counts_words() -> None:
    content = content_from_markdown("# A\n\nOne two three", PageMetadata(), "jina")
    assert content.word_count == 4
    assert content.method == "jina"
