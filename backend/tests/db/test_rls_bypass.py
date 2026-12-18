"""Ways around Row-Level Security that the app role must not have.

Each test is a trick someone with a SQL foothold as the app role might try.
"""

from collections.abc import Iterator

import psycopg
import pytest

from ntk.acl.identity import as_user
from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from tests.builders import Conn
from tests.roles import app_role


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_select_star_returns_only_allowed_rows(acme: Conn, matrix: Matrix, persona: str) -> None:
    user_id = principals_of(acme, persona)[persona].id
    with app_role(acme), as_user(acme, user_id):
        cursor = acme.execute("SELECT * FROM document")
        columns = [c.name for c in cursor.description or ()]
        slugs = {row[columns.index("slug")] for row in cursor.fetchall()}
        access_rows = acme.execute("SELECT * FROM document_access").fetchall()
    assert slugs == matrix.allowed(persona)
    principals = {p.id for p in principals_of(acme, persona).values()}
    assert {row[1] for row in access_rows} <= principals


def test_turning_row_security_off_is_refused(acme: Conn) -> None:
    kira = principals_of(acme, "kira")["kira"].id
    with app_role(acme), as_user(acme, kira):
        acme.execute("SET LOCAL row_security = off")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), acme.transaction():
            acme.execute("SELECT slug FROM document")


def test_column_statistics_reveal_nothing(acme: Conn) -> None:
    acme.execute("ANALYZE document")
    with app_role(acme):
        row = acme.execute("SELECT count(*) FROM pg_stats WHERE tablename = 'document'").fetchone()
    assert row == (0,)


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE FUNCTION public.peek(s text) RETURNS boolean LANGUAGE sql AS 'SELECT true'",
        "CREATE TEMP TABLE scratch (x int)",
        "CREATE FUNCTION pg_temp.peek(s text) RETURNS boolean LANGUAGE sql AS 'SELECT true'",
    ],
)
def test_the_app_role_cannot_create_objects(acme: Conn, statement: str) -> None:
    denied = pytest.raises(psycopg.errors.InsufficientPrivilege)
    with app_role(acme), denied, acme.transaction():
        acme.execute(statement)


def test_the_app_role_belongs_to_no_other_role(acme: Conn) -> None:
    # SET ROLE can't be tested from here: the test session logs in as a superuser, which may
    # switch to any role. What matters is that ntk_app is a member of nothing.
    row = acme.execute(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member "
        "WHERE r.rolname = 'ntk_app'"
    ).fetchone()
    assert row == (0,)


@pytest.fixture
def leaky(acme: Conn) -> Iterator[list[str]]:
    """A function that reports every value it is given (made by the admin, callable by the app)."""
    acme.execute("CREATE SCHEMA leak")
    acme.execute(
        "CREATE FUNCTION leak.peek(s text) RETURNS boolean LANGUAGE plpgsql COST 0.0000001 "
        "AS $$ BEGIN RAISE NOTICE '%', s; RETURN true; END $$"
    )
    acme.execute("GRANT USAGE ON SCHEMA leak TO ntk_app")
    seen: list[str] = []
    acme.add_notice_handler(lambda notice: seen.append(notice.message_primary or ""))
    yield seen


def test_a_leaky_function_in_a_query_only_sees_allowed_rows(
    acme: Conn, matrix: Matrix, leaky: list[str]
) -> None:
    kira = principals_of(acme, "kira")["kira"].id
    with app_role(acme), as_user(acme, kira):
        acme.execute("SELECT count(*) FROM document WHERE leak.peek(slug)")
    assert set(leaky) == matrix.allowed("kira")
