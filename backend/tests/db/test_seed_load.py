"""Loading the Acme org into the database, read back through Row-Level Security's own resolver."""

import pytest

from ntk.acl.identity import as_user
from ntk.seed.items import load_manifest
from ntk.seed.load import SeedMismatch, add_new_items, clear, is_empty, write_org
from ntk.seed.org import load_org
from tests.builders import Conn
from tests.conftest import Run
from tests.roles import app_role

ACME = load_org()
MANIFEST = load_manifest()


def test_the_database_resolves_every_persons_groups_like_the_org_file(db: Conn) -> None:
    ids = write_org(db, ACME)
    with app_role(db):
        for person in ACME.people:
            with as_user(db, ids[person.name]):
                # The function runs as its owner, so it can read the identity tables.
                rows = db.execute("SELECT unnest(ntk_current_principals())").fetchall()
            names = {name for name, pid in ids.items() if pid in {r[0] for r in rows}}
            assert names == {person.name} | ACME.groups_of(person.name), person.name


def test_clear_empties_the_seeded_tables(db: Conn) -> None:
    write_org(db, ACME)
    assert not is_empty(db)
    clear(db)
    assert is_empty(db)


def _access(conn: Conn, slug: str) -> set[str]:
    rows = conn.execute(
        "SELECT p.name FROM document d JOIN document_access a ON a.document_id = d.id "
        "JOIN principal p ON p.id = a.principal_id WHERE d.slug = %s",
        (slug,),
    ).fetchall()
    return {r[0] for r in rows}


def test_adding_new_items_adds_only_the_missing_ones_with_their_access(acme: Conn) -> None:
    before = _access(acme, "staff-directory")
    acme.execute("DELETE FROM document WHERE slug = %s", ("staff-directory",))
    assert list(add_new_items(acme, MANIFEST, ACME)) == ["staff-directory"]
    assert _access(acme, "staff-directory") == before == {"all-staff"}
    assert add_new_items(acme, MANIFEST, ACME) == {}


def test_adding_new_items_refuses_when_the_org_in_the_database_differs(acme: Conn) -> None:
    acme.execute("DELETE FROM document WHERE slug = %s", ("intern-program-2026",))
    acme.execute("DELETE FROM principal WHERE kind = 'group' AND name = 'interns'")
    with pytest.raises(SeedMismatch, match="interns"):
        add_new_items(acme, MANIFEST, ACME)
    assert _access(acme, "intern-program-2026") == set()


def test_seed_add_new_on_an_up_to_date_database_changes_nothing(ntk: Run) -> None:
    code, out, _ = ntk("seed", "--add-new")
    assert (code, out.strip()) == (0, "Added 0 new items (none) and 0 chunks.")
