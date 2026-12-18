"""Split a document into chunks that remember exactly where they came from.

Every chunk is a slice of the original text: `text[start:end] == chunk.text`, with 1-based line
numbers and the Markdown heading path it sits under. Citations (Chapter 3) point back to these
positions, so the slicing must be exact and deterministic.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

MAX_CHARS = 1200  # hard limit per chunk
TARGET_CHARS = 900  # stop adding blocks to a chunk once it is this long

_BLOCK = re.compile(r"[^\n]*\S[^\n]*(?:\n[^\n]*\S[^\n]*)*")  # runs of non-blank lines
_HEADING = re.compile(r"(#{1,6})\s+(.*\S)")


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    text: str
    start: int  # character offsets into the document: text == document[start:end]
    end: int
    line_start: int  # 1-based, inclusive
    line_end: int
    heading: str | None  # e.g. "Runbook: Postgres failover > Steps"; None for code


def _pieces(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Split the span into pieces of at most MAX_CHARS: at line breaks, else at spaces."""
    while end - start > MAX_CHARS:
        window = text[start : start + MAX_CHARS]
        cut = window.rfind("\n")
        if cut <= 0:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = MAX_CHARS
        piece_end = start + len(window[:cut].rstrip())
        if piece_end > start:
            yield start, piece_end
        start += cut
        while start < end and text[start].isspace():
            start += 1
    if end > start:
        yield start, end


def chunk_text(text: str, *, markdown: bool = True) -> list[Chunk]:
    """Chunks of `text`, in order, together covering every non-blank character."""
    chunks: list[Chunk] = []
    headings: list[str] = []
    current: tuple[int, int] | None = None
    current_heading: str | None = None

    def flush() -> None:
        nonlocal current
        if current is not None:
            start, end = current
            chunks.append(
                Chunk(
                    ordinal=len(chunks),
                    text=text[start:end],
                    start=start,
                    end=end,
                    line_start=text.count("\n", 0, start) + 1,
                    line_end=text.count("\n", 0, end) + 1,
                    heading=current_heading,
                )
            )
            current = None

    for block in _BLOCK.finditer(text):
        block_start = block.start() + len(block.group()) - len(block.group().lstrip())
        block_end = block.start() + len(block.group().rstrip())
        heading = _HEADING.match(block.group().lstrip()) if markdown else None
        if heading:
            flush()  # a heading always starts a new chunk
            level = len(heading.group(1))
            headings[level - 1 :] = [heading.group(2)]
        for start, end in _pieces(text, block_start, block_end):
            if current is not None and (
                end - current[0] > MAX_CHARS or current[1] - current[0] >= TARGET_CHARS
            ):
                flush()
            if current is None:
                current = (start, end)
                current_heading = " > ".join(headings) if markdown and headings else None
            else:
                current = (current[0], end)
    flush()
    return chunks
