"""Write audit events. Runs as the app role under the user's identity; never reads the log."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import psycopg

from ntk.acl.identity import as_user

INSERT_SQL = """
INSERT INTO audit_event
    (user_id, action, question, model, shown_chunk_ids, cited_chunk_ids, found, acted_by)
VALUES
    (%(user_id)s, 'answer', %(question)s, %(model)s, %(shown)s, %(cited)s, %(found)s, %(acted_by)s)
"""


def record_answer(
    conn: psycopg.Connection[Any],
    user_id: UUID,
    question: str,
    *,
    model: str,
    shown: Sequence[UUID],
    cited: Sequence[UUID],
    found: bool,
    groups: Sequence[str] | None = None,
    acted_by: str | None = None,
) -> None:
    """Record one answered (or declined) question. Fails if `user_id` isn't the identity."""
    with as_user(conn, user_id, groups):
        conn.execute(
            INSERT_SQL,
            {
                "user_id": user_id,
                "question": question,
                "model": model,
                "shown": list(shown),
                "cited": list(cited),
                "found": found,
                "acted_by": acted_by,
            },
        )
