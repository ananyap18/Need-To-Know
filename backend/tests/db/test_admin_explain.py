"""`ntk_explain` on the app role: the resolver's answers, for search admins only, audited."""

from uuid import UUID

import psycopg
import pytest

from ntk.acl.admin import ADMIN_GROUP, NOT_ADMIN, Explanation, NotAdmin, explain_for_admin
from ntk.acl.identity import as_user
from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import UnknownDocument, UnknownUser, explain, principals_of
from tests.builders import Conn
from tests.conftest import SEARCH_ADMIN, token_groups
from tests.roles import app_role

ADMIN = SEARCH_ADMIN
NOT_ADMINS = sorted(set(PERSONAS) - {ADMIN})
EXPLAIN_EVENTS = (
    "SELECT user_id, question, found, model, shown_chunk_ids, cited_chunk_ids "
    "FROM audit_event WHERE action = 'explain' ORDER BY question"  # `at` is per transaction
)


def _id(conn: Conn, person: str) -> UUID:
    return principals_of(conn, person)[person].id


def _as(
    conn: Conn, asker: str, user: str, document: str, groups: list[str] | None = None
) -> Explanation:
    asker_id = _id(conn, asker)  # looked up as the admin; the app role can't read principals
    with app_role(conn):
        return explain_for_admin(conn, asker_id, user, document, groups)


def test_only_lucia_is_a_search_admin_among_the_personas() -> None:
    assert [p for p in sorted(PERSONAS) if ADMIN_GROUP in token_groups(p)] == [ADMIN]


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_an_admin_gets_the_resolvers_decision_and_groups(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    for pot in (i for i in matrix.manifest.items if i.canary):
        got = _as(acme, ADMIN, persona, pot.slug, token_groups(ADMIN))
        assert got.decision == explain(acme, persona, pot.slug), pot.slug
        assert got.principals == principals_of(acme, persona)
        assert got.decision.reason == matrix.cell(persona, pot.slug).reason


@pytest.mark.parametrize("persona", NOT_ADMINS)
@pytest.mark.parametrize("document", ["hr-hiring-plan", "no-such-doc"])
def test_anyone_else_is_refused_the_same_way_whatever_they_ask(
    acme: Conn, persona: str, document: str
) -> None:
    with pytest.raises(NotAdmin):
        _as(acme, persona, "bob", document, token_groups(persona))
    assert acme.execute(EXPLAIN_EVENTS).fetchall() == []


def test_leaving_search_admins_in_keycloak_takes_effect_at_once(acme: Conn) -> None:
    fresh = [g for g in token_groups(ADMIN) if g != ADMIN_GROUP]
    with pytest.raises(NotAdmin):
        _as(acme, ADMIN, "bob", "hr-hiring-plan", fresh)


def test_a_group_claimed_only_by_the_token_grants_nothing(acme: Conn) -> None:
    with pytest.raises(NotAdmin):
        _as(acme, "bob", "bob", "hr-hiring-plan", [*token_groups("bob"), ADMIN_GROUP])


def test_without_an_identity_the_function_refuses(acme: Conn) -> None:
    with (
        app_role(acme),
        pytest.raises(psycopg.Error) as refused,
        acme.transaction(),
    ):
        acme.execute("SELECT ntk_explain('bob', 'hr-hiring-plan')")
    assert refused.value.sqlstate == NOT_ADMIN


def test_other_database_errors_are_not_mistaken_for_a_refusal(acme: Conn) -> None:
    lucia = _id(acme, ADMIN)
    acme.execute("REVOKE EXECUTE ON FUNCTION ntk_explain(text, text) FROM ntk_app")
    with app_role(acme), pytest.raises(psycopg.errors.InsufficientPrivilege):
        explain_for_admin(acme, lucia, "bob", "hr-hiring-plan")


@pytest.mark.parametrize(
    ("user", "document", "error"),
    [
        ("nobody", "hr-hiring-plan", UnknownUser),
        ("engineering", "hr-hiring-plan", UnknownUser),  # a group is not a user
        ("bob", "no-such-doc", UnknownDocument),
    ],
)
def test_an_admin_learns_of_unknown_users_and_documents(
    acme: Conn, user: str, document: str, error: type[Exception]
) -> None:
    with pytest.raises(error):
        _as(acme, ADMIN, user, document)


def test_each_explanation_is_audited_as_the_admin(acme: Conn) -> None:
    _as(acme, ADMIN, "bob", "hr-hiring-plan")
    with pytest.raises(UnknownDocument):
        _as(acme, ADMIN, "bob", "no-such-doc")
    lucia = _id(acme, ADMIN)
    assert acme.execute(EXPLAIN_EVENTS).fetchall() == [
        (lucia, "why can bob see hr-hiring-plan", True, None, None, None),
        (lucia, "why can bob see no-such-doc", False, None, None, None),
    ]


def test_the_app_cannot_forge_an_explain_event(acme: Conn) -> None:
    lucia = _id(acme, ADMIN)
    with (
        app_role(acme),
        as_user(acme, lucia),
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        acme.transaction(),
    ):
        acme.execute(
            "INSERT INTO audit_event (user_id, action, question, found) "
            "VALUES (%s, 'explain', 'why can bob see x', true)",
            (lucia,),
        )
