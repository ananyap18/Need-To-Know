"""Permission-safe hybrid search: keyword and vector search, fused by rank, then reranked.

Every query runs as the app role with the user's identity, so Row-Level Security filters chunks
inside the database: an unauthorised chunk can't come back, whatever the query. As a guard,
search refuses to run on a connection that isn't acting as the app role (the admin is a
superuser, and superusers bypass Row-Level Security).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

import psycopg

from ntk.acl.identity import as_user
from ntk.ingest.embedding import Embedder, to_pgvector
from ntk.ingest.store import passage_text
from ntk.search.rerank import Reranker

APP_ROLE = "ntk_app"
RRF_K = 60  # the usual reciprocal rank fusion constant
DEFAULT_LIMIT = 10
CANDIDATES = 50  # how many results each method contributes before fusion
RERANK_DEPTH = 30  # fused hits a reranker re-scores (as in the retrieval test)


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
    score: float  # higher is better: the reranker's score, or the fused score without one


KEYWORD_SQL = """
SELECT c.id
FROM chunk c, websearch_to_tsquery('english', %(query)s) q
WHERE c.search_vector @@ q
ORDER BY ts_rank_cd(c.search_vector, q) DESC, c.id
LIMIT %(limit)s
"""

# HNSW returns its nearest candidates before the policy filters them; iterative scan keeps
# searching the index until enough visible chunks are found (pgvector 0.8+).
VECTOR_SETTINGS_SQL = "SELECT set_config('hnsw.iterative_scan', 'strict_order', true)"

VECTOR_SQL = """
SELECT c.id
FROM chunk c
WHERE c.embedding IS NOT NULL
ORDER BY c.embedding <=> %(vector)s::vector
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
    embedder: Embedder,
    reranker: Reranker | None = None,
    limit: int = DEFAULT_LIMIT,
    groups: Sequence[str] | None = None,
) -> list[Hit]:
    """The chunks that best match `query` among those `user_id` may see, best first.

    With a reranker, the top `RERANK_DEPTH` fused hits are re-scored and reordered. It only
    reorders hits already fetched under the user's identity: it can't add any.
    """
    _require_app_role(conn)
    if not query.strip():
        return []
    vector = to_pgvector(embedder.embed_query(query))  # outside the database: sees no chunks
    with as_user(conn, user_id, groups):
        keyword_params = {"query": query, "limit": CANDIDATES}
        keyword = [r[0] for r in conn.execute(KEYWORD_SQL, keyword_params).fetchall()]
        conn.execute(VECTOR_SETTINGS_SQL)
        vector_params = {"vector": vector, "limit": CANDIDATES}
        nearest = [r[0] for r in conn.execute(VECTOR_SQL, vector_params).fetchall()]
        fused = fuse([keyword, nearest])[: max(limit, RERANK_DEPTH) if reranker else limit]
        rows = conn.execute(HITS_SQL, {"ids": [chunk_id for chunk_id, _ in fused]}).fetchall()
    by_id = {r[0]: r for r in rows}
    hits = [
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
    if reranker is None or not hits:
        return hits[:limit]
    scores = reranker.score(query, [passage_text(h.title, h.text) for h in hits])
    reranked = sorted(zip(scores, hits, strict=True), key=lambda pair: -pair[0])  # stable
    return [replace(h, score=s) for s, h in reranked[:limit]]
