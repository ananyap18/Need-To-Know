"""Store chunks. Runs as the admin: the app role can only read."""

from typing import Any

import psycopg

from ntk.ingest.chunking import chunk_text


def chunk_documents(conn: psycopg.Connection[Any]) -> int:
    """(Re)build the chunks of every document; returns how many chunks were written."""
    conn.execute("DELETE FROM chunk")
    rows = []
    for doc_id, kind, body in conn.execute("SELECT id, kind, body FROM document ORDER BY slug"):
        for c in chunk_text(body, markdown=kind != "code"):
            rows.append(
                (doc_id, c.ordinal, c.heading, c.text, c.start, c.end, c.line_start, c.line_end)
            )
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO chunk (document_id, ordinal, heading, body, char_start, char_end, "
            "line_start, line_end) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            rows,
        )
    return len(rows)
