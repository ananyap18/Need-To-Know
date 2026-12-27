"""Store chunks and their embeddings. Runs as the admin: the app role can only read."""

from collections.abc import Collection
from typing import Any
from uuid import UUID

import psycopg

from ntk.ingest.chunking import chunk_text
from ntk.ingest.embedding import Embedder, to_pgvector

BATCH = 256  # chunks embedded per call


def passage_text(title: str, chunk: str) -> str:
    """What gets embedded for a chunk: its document's title, then its text."""
    return f"{title}\n{chunk}"


def chunk_documents(
    conn: psycopg.Connection[Any], embedder: Embedder, only: Collection[UUID] | None = None
) -> int:
    """(Re)build and embed the chunks of every document, or of the documents in `only`; returns
    how many chunks were written."""
    if only is None:
        conn.execute("DELETE FROM chunk")
        documents = conn.execute("SELECT id, kind, title, body FROM document ORDER BY slug")
    else:
        ids = list(only)
        conn.execute("DELETE FROM chunk WHERE document_id = ANY(%s)", (ids,))
        documents = conn.execute(
            "SELECT id, kind, title, body FROM document WHERE id = ANY(%s) ORDER BY slug", (ids,)
        )
    rows = []
    for doc_id, kind, title, body in documents.fetchall():
        for c in chunk_text(body, markdown=kind != "code"):
            position = (c.ordinal, c.heading, c.text, c.start, c.end, c.line_start, c.line_end)
            rows.append((doc_id, *position, title, c.heading or "", c.text))
    texts = [passage_text(row[-3], row[-1]) for row in rows]
    vectors = []
    for start in range(0, len(texts), BATCH):
        vectors += embedder.embed_documents(texts[start : start + BATCH])
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO chunk (document_id, ordinal, heading, body, char_start, char_end, "
            "line_start, line_end, search_vector, embedding) VALUES (%s, %s, %s, %s, %s, %s, "
            "%s, %s, setweight(to_tsvector('english', %s), 'A') "
            "|| setweight(to_tsvector('english', %s), 'B') || to_tsvector('english', %s), "
            "%s::vector)",
            [(*row, to_pgvector(v)) for row, v in zip(rows, vectors, strict=True)],
        )
    conn.execute("ANALYZE chunk")  # fresh statistics, so the planner picks the indexes
    return len(rows)
