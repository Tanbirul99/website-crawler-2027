"""Heading-aware Markdown chunking for retrieval (RAG).

1. Parse the Markdown into blocks: headings, paragraphs/lists, fenced code
   blocks and tables. Code blocks and tables are never cut unless a single one
   is larger than ``max_block_tokens``; then code is split by lines (each
   piece re-fenced) and tables by rows (each piece repeats the header).
2. Pack blocks into chunks of about ``target_tokens``. A new chunk starts at a
   heading when the next section would not fit; inside a section the next
   chunk repeats about ``overlap_tokens`` of the previous chunk's text.
3. A chunk is closed only once it has ``min_tokens``; a short last chunk is
   merged into the one before. So every chunk is within
   [min_tokens, max_tokens], except the only chunk of a very short page.

Token counts are estimates: characters / 4 (ARCHITECTURE §4.2).
"""

import math
import re
from dataclasses import dataclass
from typing import Literal

from app.config import ChunkConfig

BlockKind = Literal["heading", "text", "code", "table", "overlap"]

_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_SENTENCE_RE = re.compile(r"(?<=[.!?।])\s+")
MAX_HEADING_CHARS = 200


def estimate_tokens(text: str | int) -> int:
    """Estimated tokens of a text, or of a text with this many characters."""
    return math.ceil((text if isinstance(text, int) else len(text)) / 4)


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    path: tuple[str, ...]

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text)


@dataclass(frozen=True)
class ChunkText:
    text: str
    heading_path: list[str]
    tokens: int


# --- parsing -------------------------------------------------------------------


def parse_blocks(markdown: str) -> list[Block]:
    lines = markdown.replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    paragraph: list[str] = []

    def path() -> tuple[str, ...]:
        return tuple(title for _, title in stack)

    def flush_paragraph() -> None:
        text = "\n".join(paragraph).strip()
        if text:
            blocks.append(Block("text", text, path()))
        paragraph.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        fence = _FENCE_RE.match(line)
        heading = _HEADING_RE.match(line)
        if fence:
            flush_paragraph()
            marker = fence.group(1)
            end = i + 1
            while end < len(lines) and not _closes_fence(lines[end], marker):
                end += 1
            blocks.append(Block("code", "\n".join(lines[i : end + 1]).strip(), path()))
            i = end + 1
            continue
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            title = heading.group(2).strip()[:MAX_HEADING_CHARS]
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            blocks.append(Block("heading", f"{'#' * level} {title}", path()))
        elif stripped.startswith("|"):
            flush_paragraph()
            end = i
            while end < len(lines) and lines[end].strip().startswith("|"):
                end += 1
            blocks.append(Block("table", "\n".join(lines[i:end]).strip(), path()))
            i = end
            continue
        elif not stripped:
            flush_paragraph()
        else:
            paragraph.append(line.rstrip())
        i += 1
    flush_paragraph()
    return blocks


def _closes_fence(line: str, marker: str) -> bool:
    stripped = line.strip()
    return stripped.startswith(marker) and set(stripped) == {marker[0]}


# --- splitting oversized blocks ----------------------------------------------------


def split_block(block: Block, max_tokens: int) -> list[Block]:
    if block.tokens <= max_tokens:
        return [block]
    if block.kind == "code":
        return _split_code(block, max_tokens)
    if block.kind == "table":
        return _split_table(block, max_tokens)
    pieces = _pack_pieces(_text_units(block.text, max_tokens), max_tokens, joiner=" ")
    return [Block(block.kind, piece, block.path) for piece in pieces]


def _text_units(text: str, max_tokens: int) -> list[str]:
    """Sentences (or lines of a list); a unit that is still too long is cut by words."""
    units: list[str] = []
    for line in text.split("\n"):
        for sentence in _SENTENCE_RE.split(line):
            if estimate_tokens(sentence) <= max_tokens:
                units.append(sentence)
            else:
                units += _pack_pieces(_hard_cut(sentence, max_tokens * 4), max_tokens, " ")
    return [unit for unit in units if unit.strip()]


def _hard_cut(text: str, max_chars: int) -> list[str]:
    parts: list[str] = []
    for word in text.split():
        while len(word) > max_chars:  # a "word" longer than a whole chunk (e.g. base64)
            parts.append(word[:max_chars])
            word = word[max_chars:]
        parts.append(word)
    return parts


def _pack_pieces(units: list[str], max_tokens: int, joiner: str) -> list[str]:
    pieces: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}{joiner}{unit}" if current else unit
        if current and estimate_tokens(candidate) > max_tokens:
            pieces.append(current)
            current = unit
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _split_code(block: Block, max_tokens: int) -> list[Block]:
    lines = block.text.split("\n")
    opening = lines[0]
    match = _FENCE_RE.match(opening)
    marker = match.group(1) if match else "```"
    body = lines[1:-1] if len(lines) > 1 and _closes_fence(lines[-1], marker) else lines[1:]
    budget = max_tokens - estimate_tokens(opening + marker) - 1
    # Code keeps its lines and indentation; only a single overlong line is cut.
    units = [piece for line in body for piece in _hard_cut_row(line, budget * 4)]
    pieces = _pack_pieces(units, budget, joiner="\n")
    return [Block("code", f"{opening}\n{piece}\n{marker}", block.path) for piece in pieces]


def _split_table(block: Block, max_tokens: int) -> list[Block]:
    rows = block.text.split("\n")
    header = (
        rows[:2] if len(rows) > 1 and set(rows[1].replace("|", "").strip()) <= set(":- ") else []
    )
    head = "\n".join(header)
    budget = max_tokens - estimate_tokens(head) - 1
    body = [piece for row in rows[len(header) :] for piece in _hard_cut_row(row, budget * 4)]
    pieces = _pack_pieces(body, budget, joiner="\n")
    return [Block("table", f"{head}\n{piece}" if head else piece, block.path) for piece in pieces]


def _hard_cut_row(row: str, max_chars: int) -> list[str]:
    return [row[i : i + max_chars] for i in range(0, len(row), max_chars)] or [row]


# --- packing ---------------------------------------------------------------------


def chunk_markdown(
    markdown: str, config: ChunkConfig | None = None, *, root: str = ""
) -> list[ChunkText]:
    """Split one page's Markdown into chunks. ``root`` labels text before any heading."""
    config = config or ChunkConfig()
    blocks = [
        piece
        for block in parse_blocks(markdown)
        for piece in split_block(block, config.max_block_tokens)
    ]
    section_chars = _section_sizes(blocks)

    # Sizes are tracked in characters of the joined text (two newlines between blocks).
    chunks: list[list[Block]] = []
    current: list[Block] = []
    chars = 0
    for index, block in enumerate(blocks):
        if current and estimate_tokens(chars) >= config.min_tokens:
            if block.kind == "heading":
                if estimate_tokens(chars + 2 + section_chars[index]) > config.target_tokens:
                    chunks.append(current)
                    current, chars = [], 0
            elif estimate_tokens(chars + 2 + len(block.text)) > config.target_tokens:
                chunks.append(current)
                current = _overlap(current, block, config.overlap_tokens)
                chars = _joined_len(current)
        chars += len(block.text) + (2 if current else 0)
        current.append(block)
    if current:
        if chunks and estimate_tokens(chars) < config.min_tokens:
            chunks[-1] = chunks[-1] + [b for b in current if b.kind != "overlap"]
        else:
            chunks.append(current)

    result: list[ChunkText] = []
    for chunk in chunks:
        text = "\n\n".join(b.text for b in chunk).strip()
        if not text:
            continue
        first = next((b for b in chunk if b.kind != "overlap"), chunk[0])
        path = list(first.path) or ([root] if root else [])
        result.append(ChunkText(text=text, heading_path=path, tokens=estimate_tokens(text)))
    return result


def _joined_len(blocks: list[Block]) -> int:
    return sum(len(b.text) for b in blocks) + 2 * max(len(blocks) - 1, 0)


def _section_sizes(blocks: list[Block]) -> list[int]:
    """For each heading block: characters until the next heading. Other blocks: 0."""
    sizes = [0] * len(blocks)
    for index, block in enumerate(blocks):
        if block.kind != "heading":
            continue
        end = index + 1
        while end < len(blocks) and blocks[end].kind != "heading":
            end += 1
        sizes[index] = _joined_len(blocks[index:end])
    return sizes


def _overlap(previous: list[Block], following: Block, overlap_tokens: int) -> list[Block]:
    """The tail of the previous chunk, when the next block continues the same section."""
    last = previous[-1]
    if overlap_tokens <= 0 or last.kind != "text" or following.path != last.path:
        return []
    words = last.text.split()
    tail: list[str] = []
    while words and estimate_tokens(" ".join(tail)) < overlap_tokens:
        tail.insert(0, words.pop())
    if not words:  # the whole block would repeat; skip overlap instead
        return []
    return [Block("overlap", "… " + " ".join(tail), last.path)]
