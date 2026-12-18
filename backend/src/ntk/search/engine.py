"""Permission-safe search: keyword search now, vector search once embeddings land, fused by rank.

Every query runs as the app role with the user's identity, so Row-Level Security filters chunks
inside the database: an unauthorised chunk can't come back, whatever the query. As a guard,
search refuses to run on a connection that isn't acting as the app role (the admin is a
superuser, and superusers bypass Row-Level Security).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg

from ntk.acl.identity import as_user

APP_ROLE = "ntk_app"
RRF_K = 60  # the usual reciprocal rank fusion constant
DEFAULT_LIMIT = 10
CANDIDATES = 50  # how many results each method contributes before fusion


class NotAppRole(RuntimeError):
    """Search was called on a connection that could bypass Row-Level Security."""


@dataclass(frozen=True)
class Hit:
    chunk_id: UUID
    slug: str
    title: str
    heading: str | None
    text: str
    line_start: int
    line_end: int
    score: float  # fused score: higher is better


KEYWORD_SQL = """
SELECT c.id
FROM chunk c, websearch_to_tsquery('english', %(query)s) q
WHERE c.search_vector @@ q
ORDER BY ts_rank_cd(c.search_vector, q) DESC, c.id
LIMIT %(limit)s
"""

HITS_SQL = """
SELECT c.id, d.slug, d.title, c.heading, c.body, c.line_start, c.line_end
FROM chunk c JOIN document d ON d.id = c.document_id
WHERE c.id = ANY (%(ids)s)
"""


def fuse(rankings: Sequence[Sequence[UUID]], k: int = RRF_K) -> list[tuple[UUID, float]]:
    """Reciprocal rank fusion: each list adds 1 / (k + rank) for each id it ranks."""
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], str(item[0])))


def _require_app_role(conn: psycopg.Connection[Any]) -> None:
    row = conn.execute("SELECT current_user").fetchone()
    if row is None or row[0] != APP_ROLE:
        raise NotAppRole(f"search must run as {APP_ROLE}, not {row[0] if row else '?'}")


def search(
    conn: psycopg.Connection[Any],
    user_id: UUID,
    query: str,
    *,
    limit: int = DEFAULT_LIMIT,
) -> list[Hit]:
    """The chunks that best match `query` among those `user_id` may see, best first."""
    _require_app_role(conn)
    if not query.strip():
        return []
    with as_user(conn, user_id):
        params = {"query": query, "limit": CANDIDATES}
        keyword = [r[0] for r in conn.execute(KEYWORD_SQL, params).fetchall()]
        fused = fuse([keyword])[:limit]
        rows = conn.execute(HITS_SQL, {"ids": [chunk_id for chunk_id, _ in fused]}).fetchall()
    by_id = {r[0]: r for r in rows}
    return [
        Hit(
            chunk_id=chunk_id,
            slug=by_id[chunk_id][1],
            title=by_id[chunk_id][2],
            heading=by_id[chunk_id][3],
            text=by_id[chunk_id][4],
            line_start=by_id[chunk_id][5],
            line_end=by_id[chunk_id][6],
            score=score,
        )
        for chunk_id, score in fused
        if chunk_id in by_id
    ]
