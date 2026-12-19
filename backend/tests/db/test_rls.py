"""Row-Level Security: the app role sees only what the current user may see, and nothing else.

The queries here deliberately have no permission filter ("forgotten filter" tests): the database
alone must hide what the user may not see.
"""

from uuid import UUID, uuid4

import psycopg
import pytest

from ntk.acl.identity import IDENTITY_SETTING, as_user
from tests.builders import Conn, add_member, grant, make_doc, make_group, make_user
from tests.roles import APP_ROLE, app_role, seen_by


@pytest.fixture
def org(db: Conn) -> dict[str, UUID]:
    """A small org: alice in eng, eng inside staff; bob in nothing; one doc per audience."""
    ids = {
        "alice": make_user(db, "alice"),
        "bob": make_user(db, "bob"),
        "eng": make_group(db, "eng"),
        "staff": make_group(db, "staff"),
    }
    add_member(db, ids["eng"], ids["alice"])
    add_member(db, ids["staff"], ids["eng"])
    grant(db, make_doc(db, "alice-notes"), ids["alice"])
    grant(db, make_doc(db, "eng-design"), ids["eng"])
    grant(db, make_doc(db, "staff-handbook"), ids["staff"])
    grant(db, make_doc(db, "bob-review"), ids["bob"])
    make_doc(db, "nobody-memo")
    return ids


def test_without_an_identity_the_app_sees_no_documents(db: Conn, org: dict[str, UUID]) -> None:
    assert seen_by(db, None) == set()
    assert seen_by(db, None, "SELECT document_id::text FROM document_access") == set()


def test_a_user_sees_direct_group_and_nested_group_documents(
    db: Conn, org: dict[str, UUID]
) -> None:
    assert seen_by(db, org["alice"]) == {"alice-notes", "eng-design", "staff-handbook"}
    assert seen_by(db, org["bob"]) == {"bob-review"}


@pytest.mark.parametrize(
    ("listed", "alice_sees"),
    [
        (None, {"alice-notes", "eng-design", "staff-handbook"}),  # no narrowing
        (["eng", "staff"], {"alice-notes", "eng-design", "staff-handbook"}),
        (["staff"], {"alice-notes", "staff-handbook"}),  # removed from eng
        (["eng"], {"alice-notes", "eng-design"}),
        ([], {"alice-notes"}),  # removed from everything: still her own
        (
            ["staff", "bob-review", "nonsense"],
            {"alice-notes", "staff-handbook"},
        ),  # extras grant nothing
    ],
)
def test_groups_on_a_fresh_token_can_only_narrow_access(
    db: Conn, org: dict[str, UUID], listed: list[str] | None, alice_sees: set[str]
) -> None:
    assert seen_by(db, org["alice"], groups=listed) == alice_sees


def test_a_group_the_token_lists_but_the_database_lacks_grants_nothing(
    db: Conn, org: dict[str, UUID]
) -> None:
    assert seen_by(db, org["bob"], groups=["eng", "staff"]) == {"bob-review"}


@pytest.mark.parametrize("setting", ["not json", '{"eng": true}', '"eng"', "42"])
def test_a_malformed_group_list_fails_instead_of_widening(
    db: Conn, org: dict[str, UUID], setting: str
) -> None:
    with app_role(db), db.transaction():
        db.execute("SELECT set_config(%s, %s, true)", (IDENTITY_SETTING, str(org["alice"])))
        db.execute("SELECT set_config('ntk.groups', %s, true)", (setting,))
        with pytest.raises(psycopg.Error), db.transaction():
            db.execute("SELECT slug FROM document").fetchall()


def test_the_group_list_ends_with_its_block(db: Conn, org: dict[str, UUID]) -> None:
    seen_by(db, org["alice"], groups=[])
    with app_role(db):
        assert db.execute("SELECT current_setting('ntk.groups', true)").fetchone() in {
            ("",),
            (None,),
        }
    assert seen_by(db, org["alice"]) == {"alice-notes", "eng-design", "staff-handbook"}


def test_counting_without_a_filter_still_counts_only_visible_documents(
    db: Conn, org: dict[str, UUID]
) -> None:
    assert seen_by(db, org["bob"], "SELECT count(*)::text FROM document") == {"1"}


def test_access_entries_of_other_principals_stay_hidden(db: Conn, org: dict[str, UUID]) -> None:
    query = "SELECT principal_id::text FROM document_access"
    assert seen_by(db, org["bob"], query) == {str(org["bob"])}


@pytest.mark.parametrize("who", ["eng", "unknown"])
def test_only_an_existing_user_can_be_the_identity(
    db: Conn, org: dict[str, UUID], who: str
) -> None:
    identity = org.get(who, uuid4())
    assert seen_by(db, identity) == set()


def test_a_malformed_identity_fails_instead_of_matching(db: Conn, org: dict[str, UUID]) -> None:
    with app_role(db), db.transaction():
        db.execute("SELECT set_config(%s, %s, true)", (IDENTITY_SETTING, "not-a-uuid"))
        with pytest.raises(psycopg.errors.InvalidTextRepresentation), db.transaction():
            db.execute("SELECT slug FROM document")


def test_the_identity_ends_with_its_block(db: Conn, org: dict[str, UUID]) -> None:
    with app_role(db):
        with as_user(db, org["alice"]):
            pass
        assert db.execute("SELECT slug FROM document").fetchall() == []


def test_a_group_cycle_does_not_hang_and_grants_both_groups(db: Conn) -> None:
    carol, a, b = make_user(db, "carol"), make_group(db, "ring-a"), make_group(db, "ring-b")
    add_member(db, a, carol)
    add_member(db, b, a)
    add_member(db, a, b)
    grant(db, make_doc(db, "ring-b-doc"), b)
    assert seen_by(db, carol) == {"ring-b-doc"}


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM principal",
        "SELECT * FROM app_user",
        "SELECT * FROM group_member",
        "INSERT INTO document (slug, kind, title, body) VALUES ('x', 'doc', 'x', '')",
        "UPDATE document SET title = 'x'",
        "DELETE FROM document_access",
    ],
)
def test_the_app_role_can_only_read_document_tables(
    db: Conn, org: dict[str, UUID], statement: str
) -> None:
    with (
        app_role(db),
        as_user(db, org["alice"]),
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        db.transaction(),
    ):
        db.execute(statement)


def test_the_app_role_cannot_bypass_rls_or_own_tables(db: Conn) -> None:
    row = db.execute(
        "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb FROM pg_roles "
        "WHERE rolname = %s",
        (APP_ROLE,),
    ).fetchone()
    assert row == (False, False, False, False)
    owned = db.execute(
        "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tableowner = %s",
        (APP_ROLE,),
    ).fetchone()
    assert owned == (0,)


def test_security_definer_functions_are_owned_by_a_role_that_bypasses_rls(db: Conn) -> None:
    # ntk_explain reads document content tables and writes the audit log, all with forced RLS:
    # an owner without BYPASSRLS would see only the caller's rows (migration 0013).
    rows = db.execute(
        "SELECT p.proname, r.rolsuper OR r.rolbypassrls FROM pg_proc p "
        "JOIN pg_roles r ON r.oid = p.proowner "
        "WHERE p.prosecdef AND p.pronamespace = 'public'::regnamespace"
    ).fetchall()
    assert "ntk_explain" in {name for name, _ in rows}
    assert [name for name, bypasses in rows if not bypasses] == []


# Tables the app role can't read at all, so they need no row policy. Every other table must
# force Row-Level Security: a new content table can't be forgotten.
IDENTITY_TABLES = {"alembic_version", "principal", "app_user", "app_group", "group_member"}


def test_every_table_but_identity_tables_forces_rls(db: Conn) -> None:
    rows = db.execute(
        "SELECT c.relname, c.relrowsecurity AND c.relforcerowsecurity, "
        "       has_table_privilege('ntk_app', c.oid, 'SELECT') "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind = 'r'"
    ).fetchall()
    tables = {name: (forced, readable) for name, forced, readable in rows}
    assert {"document", "document_access", "chunk"} <= set(tables)
    for name, (forced, readable) in tables.items():
        if name in IDENTITY_TABLES:
            assert not readable, f"the app role can read identity table {name}"
        else:
            assert forced, f"{name} does not force Row-Level Security"


def test_the_app_role_only_reads_except_appending_to_the_audit_log(db: Conn) -> None:
    rows = db.execute(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
        "WHERE grantee = 'ntk_app' AND privilege_type <> 'SELECT'"
    ).fetchall()
    assert rows == [("audit_event", "INSERT")]
    readable = db.execute(
        "SELECT has_table_privilege('ntk_app', 'audit_event', 'SELECT')"
    ).fetchone()
    assert readable == (False,)


def test_every_policy_computes_the_principals_once_per_query(db: Conn) -> None:
    # Called bare, the recursive group walk can run once per row (115 ms for one search).
    rows = db.execute(
        "SELECT tablename, policyname, coalesce(qual, with_check) FROM pg_policies"
    ).fetchall()
    assert len(rows) >= 4
    for table, policy, qual in rows:
        calls = qual.count("ntk_current_principals()")
        once = qual.count("( SELECT ntk_current_principals() AS ntk_current_principals)")
        assert calls == once >= 1, f"{table}.{policy} calls ntk_current_principals() per row"


def test_the_api_login_can_only_act_as_the_app_role(db: Conn) -> None:
    row = db.execute(
        "SELECT rolcanlogin, rolinherit, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, "
        "rolreplication, rolconfig FROM pg_roles WHERE rolname = 'ntk_api'"
    ).fetchone()
    assert row == (True, False, False, False, False, False, False, ["role=ntk_app"])
    member_of = db.execute(
        "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid "
        "JOIN pg_roles u ON u.oid = m.member WHERE u.rolname = 'ntk_api'"
    ).fetchall()
    assert member_of == [("ntk_app",)]
    own = db.execute(
        "SELECT count(*) FROM information_schema.role_table_grants WHERE grantee = 'ntk_api'"
    ).fetchone()
    assert own == (0,)  # by itself (after RESET ROLE) it can read nothing
