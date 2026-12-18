"""Latency baseline: how long search takes with Row-Level Security, and without it for contrast.

Measurements over the same queries:
- `keyword, no RLS` and `vector, no RLS`: each candidate query run as the admin, who bypasses
  Row-Level Security. Only a reference point: the app never searches this way.
- `keyword, RLS` and `vector, RLS`: the same queries as the app role, for each user.
- `search, RLS`: the whole `search()` call (embedding the query, both candidate queries,
  fusion, fetching the hits, reranking) for each user.

Each also records the scans its query plan uses, to show whether indexes still apply under
Row-Level Security. Reports go to `evals/runs/` (git-ignored); numbers worth keeping go to
MEMORY.md.
"""

import json
import statistics
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from ntk.acl.identity import as_user
from ntk.evals.retrieval import RUNS_DIR, load_questions
from ntk.ingest.embedding import Embedder, to_pgvector
from ntk.search.engine import (
    APP_ROLE,
    CANDIDATES,
    KEYWORD_SQL,
    VECTOR_SETTINGS_SQL,
    VECTOR_SQL,
    search,
)
from ntk.search.rerank import Reranker

# Short keyword-style queries, besides the natural-language retrieval questions.
KEYWORD_QUERIES = (
    "hiring plan",
    "deploy",
    "salary",
    "incident",
    "onboarding",
    "budget",
    "roadmap",
    "security review",
    "api",
    "customer",
)


@dataclass(frozen=True)
class Timing:
    label: str
    runs: int
    median_ms: float
    p95_ms: float
    max_ms: float
    scans: tuple[str, ...]  # plan nodes that read a table, e.g. "Seq Scan on chunk"


def default_queries() -> list[str]:
    return [q.query for q in load_questions().questions] + list(KEYWORD_QUERIES)


def summarise(label: str, times_ms: Sequence[float], scans: Iterable[str]) -> Timing:
    ordered = sorted(times_ms)
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return Timing(
        label=label,
        runs=len(ordered),
        median_ms=round(statistics.median(ordered), 3),
        p95_ms=round(p95, 3),
        max_ms=round(ordered[-1], 3),
        scans=tuple(sorted(set(scans))),
    )


def plan_scans(conn: psycopg.Connection[Any], query: str, params: Mapping[str, object]) -> set[str]:
    """The table scans in the plan of `query`, like "Bitmap Heap Scan on chunk"."""
    row = conn.execute("EXPLAIN (FORMAT JSON) " + query, params).fetchone()
    if row is None:
        raise RuntimeError("EXPLAIN returned no plan")
    found: set[str] = set()

    def walk(node: dict[str, Any]) -> None:
        if "Relation Name" in node:
            index = f" using {node['Index Name']}" if "Index Name" in node else ""
            found.add(f"{node['Node Type']} on {node['Relation Name']}{index}")
        for child in node.get("Plans", []):
            walk(child)

    walk(row[0][0]["Plan"])
    return found


def _time(run: Callable[[], object], repeats: int) -> list[float]:
    run()  # warm up: the first call pays for planning caches and page loads
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        run()
        times.append((time.perf_counter() - start) * 1000)
    return times


def _run(
    conn: psycopg.Connection[Any], sql_text: str, params: Mapping[str, object]
) -> Callable[[], object]:
    return lambda: conn.execute(sql_text, params).fetchall()


def measure(
    admin: psycopg.Connection[Any],
    users: Mapping[str, UUID],
    queries: Sequence[str],
    embedder: Embedder,
    reranker: Reranker | None = None,
    *,
    repeats: int = 3,
) -> list[Timing]:
    """Time each query for each user. `admin` must be the admin connection; it's left as admin.

    Query vectors are computed once up front, so the candidate timings are database time only;
    `search, RLS` includes embedding the query.
    """
    methods = {
        "keyword": (
            KEYWORD_SQL,
            [{"query": q, "limit": CANDIDATES} for q in queries],
        ),
        "vector": (
            VECTOR_SQL,
            [
                {"vector": to_pgvector(embedder.embed_query(q)), "limit": CANDIDATES}
                for q in queries
            ],
        ),
    }
    results = []
    with admin.transaction():
        admin.execute(VECTOR_SETTINGS_SQL)
        for name, (sql_text, all_params) in methods.items():
            times = [t for p in all_params for t in _time(_run(admin, sql_text, p), repeats)]
            scans = plan_scans(admin, sql_text, all_params[0])
            results.append(summarise(f"{name}, no RLS", times, scans))

    admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(APP_ROLE)))
    try:
        for name, (sql_text, all_params) in methods.items():
            times, found = [], set()
            for user_id in users.values():
                with as_user(admin, user_id):
                    admin.execute(VECTOR_SETTINGS_SQL)
                    found |= plan_scans(admin, sql_text, all_params[0])
                    for p in all_params:
                        times += _time(_run(admin, sql_text, p), repeats)
            results.append(summarise(f"{name}, RLS", times, found))
        whole: list[float] = []
        for user_id in users.values():
            for q in queries:
                whole += _time(
                    partial(search, admin, user_id, q, embedder=embedder, reranker=reranker),
                    repeats,
                )
        results.append(summarise("search, RLS", whole, ()))
    finally:
        admin.execute("RESET ROLE")
    return results


def format_table(timings: Sequence[Timing]) -> str:
    lines = [f"{'measurement':18} {'runs':>5} {'median ms':>10} {'p95 ms':>8} {'max ms':>8}  scans"]
    for t in timings:
        lines.append(
            f"{t.label:18} {t.runs:>5} {t.median_ms:>10.2f} {t.p95_ms:>8.2f} {t.max_ms:>8.2f}"
            f"  {'; '.join(t.scans)}"
        )
    return "\n".join(lines)


def save_report(
    timings: Sequence[Timing], users: Sequence[str], queries: int, runs_dir: Path = RUNS_DIR
) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"latency-{stamp}.json"
    report = {"users": list(users), "queries": queries, "timings": [asdict(t) for t in timings]}
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path
