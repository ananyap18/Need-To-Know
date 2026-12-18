"""Loading the Acme org into the database, read back through Row-Level Security's own resolver."""

from ntk.acl.identity import as_user
from ntk.seed.load import clear, is_empty, write_org
from ntk.seed.org import load_org
from tests.builders import Conn
from tests.roles import app_role

ACME = load_org()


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
