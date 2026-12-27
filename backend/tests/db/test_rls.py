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


@pytest.fixture
def github(db: Conn, org: dict[str, UUID]) -> dict[str, UUID]:
    """GitHub groups beside the Keycloak ones: alice in team gh-core, a child of gh-eng."""
    ids = dict(org)
    ids["gh-core"] = make_group(db, "gh-core", source="github")
    ids["gh-eng"] = make_group(db, "gh-eng", source="github")
    add_member(db, ids["gh-core"], ids["alice"])
    add_member(db, ids["gh-eng"], ids["gh-core"])
    grant(db, make_doc(db, "core-readme"), ids["gh-core"])
    grant(db, make_doc(db, "eng-repo-readme"), ids["gh-eng"])
    return ids


GH = {"core-readme", "eng-repo-readme"}


@pytest.mark.parametrize(
    ("listed", "alice_sees"),
    [
        (None, {"alice-notes", "eng-design", "staff-handbook"} | GH),
        # Keycloak never lists GitHub teams: they stay, and the Keycloak groups still narrow
        (["eng", "staff"], {"alice-notes", "eng-design", "staff-handbook"} | GH),
        (["staff"], {"alice-notes", "staff-handbook"} | GH),
        ([], {"alice-notes"} | GH),
        # listing a GitHub team on a token changes nothing
        (["gh-core", "gh-eng"], {"alice-notes"} | GH),
    ],
)
def test_token_narrowing_leaves_github_groups_to_the_sync(
    db: Conn, github: dict[str, UUID], listed: list[str] | None, alice_sees: set[str]
) -> None:
    assert seen_by(db, github["alice"], groups=listed) == alice_sees


def test_a_github_group_grants_nothing_to_people_outside_it(
    db: Conn, github: dict[str, UUID]
) -> None:
    assert seen_by(db, github["bob"], groups=["gh-core", "gh-eng"]) == {"bob-review"}
    assert seen_by(db, None) == set()


@pytest.mark.parametrize(
    ("parent", "member"),
    [("gh-eng", "eng"), ("staff", "gh-eng")],  # a Keycloak group in GitHub's, and the reverse
)
def test_groups_nest_only_within_a_source(
    db: Conn, github: dict[str, UUID], parent: str, member: str
) -> None:
    """Otherwise a Keycloak group the token dropped could reach a GitHub group, which narrowing
    keeps."""
    with pytest.raises(psycopg.errors.CheckViolation, match="within a source"), db.transaction():
        add_member(db, github[parent], github[member])


@pytest.mark.parametrize("group", ["gh-core", "gh-eng", "eng"])
def test_a_group_in_use_keeps_its_source(db: Conn, github: dict[str, UUID], group: str) -> None:
    new = "keycloak" if group.startswith("gh-") else "github"
    with pytest.raises(psycopg.errors.CheckViolation, match="keeps its source"), db.transaction():
        db.execute("UPDATE app_group SET source = %s WHERE principal_id = %s", (new, github[group]))


def test_github_accounts_link_one_login_to_one_user(db: Conn, github: dict[str, UUID]) -> None:
    db.execute("INSERT INTO github_account VALUES ('alice-gh', %s)", (github["alice"],))
    with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
        db.execute("INSERT INTO github_account VALUES ('alice-two', %s)", (github["alice"],))
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute("INSERT INTO github_account VALUES ('Alice-GH', %s)", (github["bob"],))


def test_the_app_role_cannot_read_or_write_github_accounts(
    db: Conn, github: dict[str, UUID]
) -> None:
    db.execute("INSERT INTO github_account VALUES ('alice-gh', %s)", (github["alice"],))
    queries: list[tuple[str, tuple[object, ...]]] = [
        ("SELECT login FROM github_account", ()),
        ("INSERT INTO github_account VALUES ('bob-gh', %s)", (github["bob"],)),
    ]
    for query, params in queries:
        with (
            app_role(db),
            as_user(db, github["alice"]),
            pytest.raises(psycopg.errors.InsufficientPrivilege),
            db.transaction(),
        ):
            db.execute(query, params)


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
IDENTITY_TABLES = {
    "alembic_version",
    "principal",
    "app_user",
    "app_group",
    "group_member",
    "github_account",
}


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


APPEND_ONLY = ["audit_event", "github_sync_request"]  # the app may add rows, never read them


def test_the_app_role_only_reads_except_appending_to_the_audit_log_and_sync_queue(
    db: Conn,
) -> None:
    rows = db.execute(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
        "WHERE grantee = 'ntk_app' AND privilege_type <> 'SELECT' ORDER BY table_name"
    ).fetchall()
    assert rows == [(table, "INSERT") for table in APPEND_ONLY]
    for table in APPEND_ONLY:
        readable = db.execute(
            "SELECT has_table_privilege('ntk_app', %s, 'SELECT')", (table,)
        ).fetchone()
        assert readable == (False,), table


# Policies on tables holding no one's data: the sync queue takes requests from the app as is.
IDENTITY_FREE_POLICIES = {("github_sync_request", "github_sync_request_insert")}


def test_every_policy_computes_the_principals_once_per_query(db: Conn) -> None:
    # Called bare, the recursive group walk can run once per row (115 ms for one search).
    rows = db.execute(
        "SELECT tablename, policyname, coalesce(qual, with_check) FROM pg_policies"
    ).fetchall()
    assert len(rows) >= 4
    for table, policy, qual in rows:
        if (table, policy) in IDENTITY_FREE_POLICIES:
            assert qual == "true", f"{table}.{policy} was meant to check nothing"
            continue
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
