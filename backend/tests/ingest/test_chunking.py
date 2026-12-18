"""Chunking: exact positions for citations, for any text."""

from hypothesis import given, settings
from hypothesis import strategies as st

from ntk.ingest.chunking import MAX_CHARS, Chunk, chunk_text

# Text built from words, spaces, newlines, Markdown headings and the odd very long token.
TEXTS = st.lists(
    st.one_of(
        st.text(alphabet=st.characters(codec="utf-8"), max_size=40),
        st.sampled_from(["\n", "\n\n", "  ", "# Title\n", "## Part\n", "### Sub\n", "- item\n"]),
        st.text(alphabet="abc ", min_size=MAX_CHARS, max_size=MAX_CHARS * 2),
        st.text(alphabet="x", min_size=MAX_CHARS + 1, max_size=MAX_CHARS * 2),
    ),
    max_size=40,
).map("".join)


def _check(text: str, chunks: list[Chunk]) -> None:
    covered = [False] * len(text)
    previous_end = 0
    for n, c in enumerate(chunks):
        assert c.ordinal == n
        assert c.text == text[c.start : c.end]
        assert c.text and c.text == c.text.strip()
        assert len(c.text) <= MAX_CHARS
        assert c.start >= previous_end  # in order, no overlap
        assert c.line_start == text.count("\n", 0, c.start) + 1
        assert c.line_end == text.count("\n", 0, c.end) + 1
        previous_end = c.end
        for i in range(c.start, c.end):
            covered[i] = True
    missed = [ch for ch, hit in zip(text, covered, strict=True) if not hit and not ch.isspace()]
    assert missed == []


@settings(max_examples=300)
@given(text=TEXTS, markdown=st.booleans())
def test_chunks_are_exact_ordered_bounded_slices_covering_everything(
    text: str, markdown: bool
) -> None:
    chunks = chunk_text(text, markdown=markdown)
    _check(text, chunks)
    assert chunk_text(text, markdown=markdown) == chunks  # deterministic


def test_blank_text_has_no_chunks() -> None:
    assert chunk_text("") == chunk_text(" \n\n \n") == []


def test_headings_start_chunks_and_nest() -> None:
    text = "# Guide\n\nIntro.\n\n## Setup\n\nStep one.\n\n### Detail\n\nMore.\n\n## Use\n\nGo."
    chunks = chunk_text(text)
    assert [(c.heading, c.text.splitlines()[0]) for c in chunks] == [
        ("Guide", "# Guide"),
        ("Guide > Setup", "## Setup"),
        ("Guide > Setup > Detail", "### Detail"),
        ("Guide > Use", "## Use"),
    ]
    assert (chunks[1].line_start, chunks[1].line_end) == (5, 7)


def test_code_has_no_headings_even_with_hash_comments() -> None:
    chunks = chunk_text("# a comment\nx = 1\n\n# another\ny = 2\n", markdown=False)
    assert [c.heading for c in chunks] == [None]
    assert chunks[0].text == "# a comment\nx = 1\n\n# another\ny = 2"


def test_a_long_paragraph_is_split_at_spaces() -> None:
    text = " ".join(["word"] * 600)  # about 3,000 characters, one paragraph
    chunks = chunk_text(text)
    _check(text, chunks)
    assert len(chunks) == 3
    assert all(not c.text.endswith("wor") for c in chunks)  # never mid-word
