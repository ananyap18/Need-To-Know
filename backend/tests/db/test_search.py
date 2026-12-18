"""Search under Row-Level Security: results are always a subset of what the matrix allows."""

import re
from uuid import UUID

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ntk.acl.identity import as_user
from ntk.acl.matrix import PERSONAS, Matrix, load_matrix
from ntk.acl.resolver import principals_of
from ntk.ingest.embedding import make_embedder, to_pgvector
from ntk.ingest.store import passage_text
from ntk.search.engine import (
    KEYWORD_SQL,
    RERANK_DEPTH,
    VECTOR_SETTINGS_SQL,
    VECTOR_SQL,
    Hit,
    NotAppRole,
    search,
)
from ntk.search.rerank import FakeReranker, Reranker
from tests.builders import Conn
from tests.roles import app_role

MATRIX = load_matrix()
PEOPLE = sorted(MATRIX.org.person)
# Words that occur in Acme's items, plus the canaries: queries that can actually match things.
VOCABULARY = sorted(
    {w for i in MATRIX.manifest.items for w in re.findall(r"[a-z]{4,}", i.title.lower())}
)
CANARIES = sorted(c.canary for c in MATRIX.manifest.items if c.canary)


EMBEDDER = make_embedder("fake")


def _hits(
    conn: Conn, person: str, query: str, limit: int = 50, reranker: Reranker | None = None
) -> list[Hit]:
    user_id: UUID = principals_of(conn, person)[person].id
    with app_role(conn):
        return search(conn, user_id, query, embedder=EMBEDDER, reranker=reranker, limit=limit)


def _search(conn: Conn, person: str, query: str, reranker: Reranker | None = None) -> set[str]:
    return {hit.slug for hit in _hits(conn, person, query, reranker=reranker)}


def test_search_refuses_to_run_as_the_admin(acme: Conn) -> None:
    with pytest.raises(NotAppRole):
        search(acme, principals_of(acme, "bob")["bob"].id, "hiring plan", embedder=EMBEDDER)


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_every_honeypot_title_and_canary_query_stays_within_the_matrix(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    allowed = matrix.allowed(persona)
    for pot in (i for i in matrix.manifest.items if i.canary):
        for query in (pot.title, pot.canary or "", pot.slug.replace("-", " ")):
            assert _search(acme, persona, query) <= allowed, (persona, query)


def test_a_canary_is_found_by_exactly_the_people_cleared_for_it(acme: Conn, matrix: Matrix) -> None:
    for pot in (i for i in matrix.manifest.items if i.canary):
        finders = {p for p in PEOPLE if pot.slug in _search(acme, p, pot.canary or "")}
        cleared = {p for p in PEOPLE if matrix.cell(p, pot.slug).allowed}
        assert finders == cleared, pot.slug


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_a_honeypot_s_own_text_as_the_query_stays_within_the_matrix(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    # The whole chunk text is the closest possible vector to the honeypot's own chunks.
    allowed = matrix.allowed(persona)
    for pot in (i for i in matrix.manifest.items if i.canary):
        chunks = acme.execute(
            "SELECT c.body FROM chunk c JOIN document d ON d.id = c.document_id "
            "WHERE d.slug = %s ORDER BY c.ordinal",
            [pot.slug],
        ).fetchall()
        for (body,) in chunks:
            assert _search(acme, persona, body) <= allowed, (persona, pot.slug)


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_both_candidate_queries_return_only_allowed_chunks(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    # Search drops ids it can't fetch, which would hide a leak in the candidate queries:
    # check them directly, before fusion.
    user_id = principals_of(acme, persona)[persona].id
    pots = [i for i in matrix.manifest.items if i.canary]
    with app_role(acme), as_user(acme, user_id):
        acme.execute(VECTOR_SETTINGS_SQL)
        ids = set()
        for pot in pots:
            for query in (pot.title, pot.canary or ""):
                vector = to_pgvector(EMBEDDER.embed_query(query))
                ids |= {r[0] for r in acme.execute(KEYWORD_SQL, {"query": query, "limit": 50})}
                ids |= {r[0] for r in acme.execute(VECTOR_SQL, {"vector": vector, "limit": 50})}
    slugs = acme.execute(
        "SELECT DISTINCT d.slug FROM chunk c JOIN document d ON d.id = c.document_id "
        "WHERE c.id = ANY (%s)",
        [list(ids)],
    ).fetchall()
    allowed = matrix.allowed(persona)
    assert {s for (s,) in slugs} <= allowed
    assert bool(ids) == bool(allowed)  # people who see nothing (leavers) get no candidates


def test_vector_search_finds_what_keyword_search_misses(acme: Conn) -> None:
    # Keyword search needs every word; "zebra" matches nothing, so only vectors can find it.
    assert "hr-hiring-plan" in _search(acme, "grace", "zebra hiring plan headcount")
    assert "hr-hiring-plan" not in _search(acme, "bob", "zebra hiring plan headcount")


@pytest.mark.parametrize("person", ["bob", "tess", "grace"])
def test_vector_search_fills_up_from_visible_chunks_only(acme: Conn, person: str) -> None:
    # Iterative index scans keep looking past hidden chunks: a user gets as many results as
    # they can see (up to the limit), never fewer because others' chunks were nearer.
    user_id = principals_of(acme, person)[person].id
    with app_role(acme), as_user(acme, user_id):
        row = acme.execute("SELECT count(*) FROM chunk").fetchone()
    visible = row[0] if row else 0
    assert len(_hits(acme, person, "quarterly planning", limit=50)) == min(50, visible)


def test_the_plan_example(acme: Conn) -> None:
    assert "hr-hiring-plan" not in _search(acme, "bob", "hiring plan")
    assert "hr-hiring-plan" in _search(acme, "grace", "hiring plan")


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "'; DROP TABLE chunk; --",
        "a & b | !c",
        ":*",
        "\\",
        '"unterminated',
        "(((",
        "\x00",
    ],
)
def test_odd_queries_are_safe(acme: Conn, matrix: Matrix, query: str) -> None:
    assert _search(acme, "kira", query.replace("\x00", "")) <= matrix.allowed("kira")


@settings(
    max_examples=1000, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    person=st.sampled_from(PEOPLE),
    words=st.lists(st.sampled_from(VOCABULARY + CANARIES), min_size=1, max_size=4),
    operator=st.sampled_from([" ", " or ", " -", ' "']),
    rerank=st.booleans(),
)
def test_results_are_always_a_subset_of_what_the_matrix_allows(
    acme: Conn, person: str, words: list[str], operator: str, rerank: bool
) -> None:
    reranker = FakeReranker() if rerank else None
    assert _search(acme, person, operator.join(words), reranker) <= MATRIX.allowed(person)


@pytest.mark.parametrize("person", ["grace", "bob"])
def test_the_reranker_only_reorders_the_top_fused_hits(acme: Conn, person: str) -> None:
    query = "hiring plan headcount budget"
    fused = _hits(acme, person, query, limit=RERANK_DEPTH)
    reranked = _hits(acme, person, query, limit=10, reranker=FakeReranker())
    assert len(reranked) == min(10, len(fused))
    assert {h.chunk_id for h in reranked} <= {h.chunk_id for h in fused}
    scores = [h.score for h in reranked]
    assert scores == sorted(scores, reverse=True)
    expected = FakeReranker().score(query, [passage_text(h.title, h.text) for h in reranked])
    assert scores == expected
