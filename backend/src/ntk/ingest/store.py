"""Store chunks. Runs as the admin: the app role can only read."""

from typing import Any

import psycopg

from ntk.ingest.chunking import chunk_text


def chunk_documents(conn: psycopg.Connection[Any]) -> int:
    """(Re)build the chunks of every document; returns how many chunks were written."""
    conn.execute("DELETE FROM chunk")
    rows = []
    documents = conn.execute("SELECT id, kind, title, body FROM document ORDER BY slug")
    for doc_id, kind, title, body in documents.fetchall():
        for c in chunk_text(body, markdown=kind != "code"):
            position = (c.ordinal, c.heading, c.text, c.start, c.end, c.line_start, c.line_end)
            rows.append((doc_id, *position, title, c.heading or "", c.text))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO chunk (document_id, ordinal, heading, body, char_start, char_end, "
            "line_start, line_end, search_vector) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, "
            "setweight(to_tsvector('english', %s), 'A') "
            "|| setweight(to_tsvector('english', %s), 'B') || to_tsvector('english', %s))",
            rows,
        )
    return len(rows)
