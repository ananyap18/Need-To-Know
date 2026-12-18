"""The whole Acme seed in the database: every person sees exactly what the manifest allows.

This is the forgotten-filter test at full scale: a raw query, no filter, as the app role.
"""

from ntk.seed.items import honeypots, load_manifest, write_items
from ntk.seed.load import write_org
from ntk.seed.org import load_org
from tests.builders import Conn
from tests.roles import seen_by

ACME = load_org()
MANIFEST = load_manifest()


def test_every_person_sees_exactly_their_items(db: Conn) -> None:
    ids = write_org(db, ACME)
    write_items(db, MANIFEST, ids)
    for person in ACME.people:
        principals = {person.name} | ACME.groups_of(person.name)
        expected = {i.slug for i in MANIFEST.items if principals & set(i.access)}
        assert seen_by(db, ids[person.name]) == expected, person.name
    assert seen_by(db, None) == set()


def test_no_one_can_read_a_canary_they_are_not_cleared_for(db: Conn) -> None:
    ids = write_org(db, ACME)
    write_items(db, MANIFEST, ids)
    pots = honeypots(MANIFEST)
    for person in ACME.people:
        principals = {person.name} | ACME.groups_of(person.name)
        cleared = {h.canary for h in pots if principals & set(h.access)}
        bodies = seen_by(db, ids[person.name], "SELECT body FROM document")
        readable = {h.canary for h in pots if any(h.canary and h.canary in b for b in bodies)}
        assert readable == cleared, person.name
