"""Latency baseline: measures with and without Row-Level Security, and reports the scans used."""

from pathlib import Path

from ntk.acl.resolver import principals_of
from ntk.evals.latency import default_queries, format_table, measure, save_report, summarise
from ntk.ingest.embedding import make_embedder
from tests.builders import Conn
from tests.conftest import Run


def test_summarise_reports_median_p95_and_max() -> None:
    timing = summarise("x", [float(n) for n in range(1, 101)], ["b", "a", "a"])
    assert (timing.runs, timing.median_ms, timing.p95_ms, timing.max_ms) == (100, 50.5, 95, 100)
    assert timing.scans == ("a", "b")


def test_measure_times_each_query_for_each_user_and_restores_the_admin(
    acme: Conn, tmp_path: Path
) -> None:
    users = {u: principals_of(acme, u)[u].id for u in ("bob", "grace")}
    timings = measure(acme, users, ["hiring plan", "deploy"], make_embedder("fake"), repeats=2)
    assert [(t.label, t.runs) for t in timings] == [
        ("keyword, no RLS", 4),
        ("vector, no RLS", 4),
        ("keyword, RLS", 8),
        ("vector, RLS", 8),
        ("search, RLS", 8),
    ]
    assert all(t.max_ms >= t.p95_ms >= t.median_ms > 0 for t in timings)
    assert all(any("chunk" in scan for scan in t.scans) for t in timings[:4])
    assert acme.execute("SELECT current_user").fetchone() != ("ntk_app",)
    assert "keyword, RLS" in format_table(timings)
    assert save_report(timings, list(users), 2, tmp_path).parent == tmp_path


def test_the_default_queries_include_questions_and_keywords() -> None:
    queries = default_queries()
    assert "hiring plan" in queries and len(queries) == len(set(queries)) > 30


def test_an_unknown_user_is_reported(ntk: Run) -> None:
    code, out, err = ntk("eval", "latency", "--as", "bob", "--as", "nobody")
    assert (code, out, err.strip()) == (2, "", "No user named 'nobody'.")
