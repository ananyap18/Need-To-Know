"""Search under Row-Level Security: results are always a subset of what the matrix allows."""

import re
from uuid import UUID

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ntk.acl.matrix import PERSONAS, Matrix, load_matrix
from ntk.acl.resolver import principals_of
from ntk.search.engine import NotAppRole, search
from tests.builders import Conn
from tests.roles import app_role

MATRIX = load_matrix()
PEOPLE = sorted(MATRIX.org.person)
# Words that occur in Acme's items, plus the canaries: queries that can actually match things.
VOCABULARY = sorted(
    {w for i in MATRIX.manifest.items for w in re.findall(r"[a-z]{4,}", i.title.lower())}
)
CANARIES = sorted(c.canary for c in MATRIX.manifest.items if c.canary)


def _search(conn: Conn, person: str, query: str) -> set[str]:
    user_id: UUID = principals_of(conn, person)[person].id
    with app_role(conn):
        return {hit.slug for hit in search(conn, user_id, query, limit=50)}


def test_search_refuses_to_run_as_the_admin(acme: Conn) -> None:
    with pytest.raises(NotAppRole):
        search(acme, principals_of(acme, "bob")["bob"].id, "hiring plan")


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
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    person=st.sampled_from(PEOPLE),
    words=st.lists(st.sampled_from(VOCABULARY + CANARIES), min_size=1, max_size=4),
    operator=st.sampled_from([" ", " or ", " -", ' "']),
)
def test_results_are_always_a_subset_of_what_the_matrix_allows(
    acme: Conn, person: str, words: list[str], operator: str
) -> None:
    assert _search(acme, person, operator.join(words)) <= MATRIX.allowed(person)
