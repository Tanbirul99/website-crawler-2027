"""Chunker tests: properties over many generated documents, plus edge cases."""

import random

import pytest

from app.config import ChunkConfig
from app.extract.chunker import chunk_markdown, estimate_tokens, parse_blocks, split_block

CONFIG = ChunkConfig()
WORDS = "river pump solar field market price team service village energy battery".split()


def sentence(rng: random.Random) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(4, 30))).capitalize() + "."


def random_document(seed: int) -> str:
    """Headings, paragraphs, lists, code blocks and tables of random sizes."""
    rng = random.Random(seed)
    parts: list[str] = []
    for _ in range(rng.randint(1, 25)):
        kind = rng.choices(["heading", "para", "list", "code", "table"], [3, 6, 2, 1, 1])[0]
        if kind == "heading":
            parts.append("#" * rng.randint(1, 4) + " " + sentence(rng)[:40])
        elif kind == "para":
            parts.append(" ".join(sentence(rng) for _ in range(rng.randint(1, 40))))
        elif kind == "list":
            parts.append("\n".join(f"- {sentence(rng)}" for _ in range(rng.randint(2, 30))))
        elif kind == "code":
            lines = [
                f"    value_{i} = compute({i})  # {rng.choice(WORDS)}"
                for i in range(rng.randint(1, 150))
            ]
            parts.append("```python\n" + "\n".join(lines) + "\n```")
        else:
            rows = [
                f"| {rng.choice(WORDS)} | {i} | {sentence(rng)} |"
                for i in range(rng.randint(1, 80))
            ]
            parts.append("| Name | Id | Note |\n|---|---|---|\n" + "\n".join(rows))
    return "\n\n".join(parts)


@pytest.mark.parametrize("seed", range(300))
def test_chunk_properties(seed: int) -> None:
    markdown = random_document(seed)
    chunks = chunk_markdown(markdown, CONFIG, root="Page title")
    total = estimate_tokens(markdown)

    assert chunks or not markdown.strip()
    for chunk in chunks:
        assert chunk.text.strip(), "no empty chunks"
        assert chunk.tokens == estimate_tokens(chunk.text)
        assert chunk.tokens <= CONFIG.max_tokens
        assert chunk.heading_path, "every chunk has a heading path"
        assert chunk.text.count("```") % 2 == 0, "code fences are balanced"
        lines = chunk.text.split("\n")
        for i, line in enumerate(lines):
            if line.startswith("|---"):
                assert i > 0 and lines[i - 1].startswith("| Name"), "table pieces keep the header"
    if len(chunks) > 1:
        assert all(c.tokens >= CONFIG.min_tokens for c in chunks)
    elif total >= CONFIG.min_tokens and chunks:
        assert chunks[0].tokens >= CONFIG.min_tokens


def test_short_page_is_one_small_chunk() -> None:
    chunks = chunk_markdown("Contact us at the office.", CONFIG, root="Contact")
    assert len(chunks) == 1
    assert chunks[0].heading_path == ["Contact"]
    assert chunks[0].tokens < CONFIG.min_tokens


def test_empty_page_has_no_chunks() -> None:
    assert chunk_markdown("   \n\n  ") == []


def test_heading_paths_follow_the_outline() -> None:
    filler = " ".join(["Plans for every team size and budget."] * 60)
    markdown = f"# Pricing\n\n{filler}\n\n## Team plan\n\n{filler}\n\n## Enterprise\n\n{filler}"
    paths = [c.heading_path for c in chunk_markdown(markdown, CONFIG)]
    assert paths[0] == ["Pricing"]
    assert ["Pricing", "Team plan"] in paths
    assert ["Pricing", "Enterprise"] in paths


def test_long_section_chunks_overlap() -> None:
    text = " ".join(f"Sentence number {i} talks about pumps." for i in range(300))
    chunks = chunk_markdown(f"# Long\n\n{text}", ChunkConfig(max_block_tokens=150))
    assert len(chunks) > 2
    second = chunks[1].text
    assert second.startswith("… ")
    overlap_words = second.removeprefix("… ").split()[:5]
    assert " ".join(overlap_words) in chunks[0].text


def test_new_chunk_starts_at_heading_without_overlap() -> None:
    filler = " ".join(["Words about the first topic go here."] * 70)
    markdown = f"# One\n\n{filler}\n\n# Two\n\n{filler}"
    chunks = chunk_markdown(markdown, CONFIG)
    assert any(c.text.startswith("# Two") for c in chunks)


def test_small_code_blocks_and_tables_stay_whole() -> None:
    code = "```js\nconst a = 1;\n\nconst b = 2;\n```"
    table = "| a | b |\n|---|---|\n| 1 | 2 |"
    blocks = parse_blocks(f"Intro\n\n{code}\n\n{table}\n\nOutro")
    assert [b.kind for b in blocks] == ["text", "code", "table", "text"]
    assert blocks[1].text == code


def test_unclosed_code_fence_runs_to_the_end() -> None:
    blocks = parse_blocks("```\ncode line\nmore")
    assert [b.kind for b in blocks] == ["code"]


def test_oversized_blocks_are_split_safely() -> None:
    (code,) = parse_blocks("```py\n" + "\n".join(f"    x_{i} = {i}" for i in range(400)) + "\n```")
    pieces = split_block(code, 100)
    assert len(pieces) > 1
    for piece in pieces:
        assert piece.text.startswith("```py\n") and piece.text.endswith("\n```")
        assert piece.tokens <= 100
    assert "    x_399 = 399" in pieces[-1].text  # indentation kept

    (table,) = parse_blocks(
        "| h1 | h2 |\n|---|---|\n" + "\n".join(f"| {i} | {i} |" for i in range(300))
    )
    for piece in split_block(table, 100):
        assert piece.text.startswith("| h1 | h2 |\n|---|---|\n")

    long_word = "x" * 5000
    (text,) = parse_blocks(f"Start {long_word} end")
    assert all(piece.tokens <= 100 for piece in split_block(text, 100))


def test_overlong_heading_is_truncated() -> None:
    (heading,) = parse_blocks("## " + "h" * 500)
    assert heading.path == ("h" * 200,)
