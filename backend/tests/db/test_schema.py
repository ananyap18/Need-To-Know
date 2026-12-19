"""The schema keeps identity and access data well-formed, whatever code writes to it."""

import pytest
from psycopg import errors

from tests.builders import (
    Conn,
    add_member,
    grant,
    make_doc,
    make_group,
    make_principal,
    make_user,
)
from tests.conftest import drop_database, migrate, recreate_database, throwaway_db


def test_migrations_upgrade_downgrade_and_upgrade_again() -> None:
    name = throwaway_db("ntk_test_migrations")
    recreate_database(name)
    try:
        migrate(name)
        migrate(name, "base", down=True)
        migrate(name)
    finally:
        drop_database(name)


def test_a_user_row_needs_a_user_principal(db: Conn) -> None:
    group_principal = make_principal(db, "group", "engineering")
    with pytest.raises(errors.ForeignKeyViolation), db.transaction():
        db.execute(
            "INSERT INTO app_user (principal_id, email, display_name) VALUES (%s, %s, %s)",
            (group_principal, "x@acme.test", "X"),
        )


def test_only_groups_have_members(db: Conn) -> None:
    alice, bob = make_user(db, "alice"), make_user(db, "bob")
    with pytest.raises(errors.ForeignKeyViolation), db.transaction():
        add_member(db, alice, bob)


def test_a_group_cannot_contain_itself(db: Conn) -> None:
    engineering = make_group(db, "engineering")
    with pytest.raises(errors.CheckViolation), db.transaction():
        add_member(db, engineering, engineering)


def test_groups_can_nest(db: Conn) -> None:
    engineering, platform = make_group(db, "engineering"), make_group(db, "platform")
    add_member(db, engineering, platform)
    add_member(db, platform, make_user(db, "bob"))

    count = db.execute("SELECT count(*) FROM group_member").fetchone()
    assert count == (2,)


@pytest.mark.parametrize("bad", ["Bob", "bob smith", "-bob", "bob-", "bob--smith", ""])
def test_names_and_slugs_are_lowercase_words_joined_by_dashes(db: Conn, bad: str) -> None:
    with pytest.raises(errors.CheckViolation), db.transaction():
        make_principal(db, "user", bad)
    with pytest.raises(errors.CheckViolation), db.transaction():
        make_doc(db, bad)


def test_access_entries_go_with_their_document(db: Conn) -> None:
    doc = make_doc(db, "hr-hiring-plan")
    grant(db, doc, make_group(db, "hr"))

    db.execute("DELETE FROM document WHERE id = %s", (doc,))

    assert db.execute("SELECT count(*) FROM document_access").fetchone() == (0,)


def test_a_document_kind_must_be_known(db: Conn) -> None:
    with pytest.raises(errors.CheckViolation), db.transaction():
        db.execute("INSERT INTO document (slug, kind, title, body) VALUES ('x', 'email', 'X', '')")
