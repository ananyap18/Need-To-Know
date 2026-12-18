"""The whole Acme seed in the database, held to the permission matrix.

This is the forgotten-filter test at full scale: a raw query, no filter, as the app role.
"""

from ntk.acl.matrix import Matrix
from ntk.acl.resolver import principals_of
from tests.builders import Conn
from tests.roles import seen_by


def test_every_person_sees_exactly_their_items(acme: Conn, matrix: Matrix) -> None:
    for person in matrix.org.people:
        user_id = principals_of(acme, person.name)[person.name].id
        assert seen_by(acme, user_id) == matrix.allowed(person.name), person.name
    assert seen_by(acme, None) == set()


def test_no_one_can_read_a_canary_they_are_not_cleared_for(acme: Conn, matrix: Matrix) -> None:
    pots = [c for c in matrix.cells if c.canary]
    for person in matrix.org.people:
        cleared = {c.canary for c in pots if c.person == person.name and c.allowed}
        user_id = principals_of(acme, person.name)[person.name].id
        bodies = seen_by(acme, user_id, "SELECT body FROM document")
        readable = {c.canary for c in pots if c.canary and any(c.canary in b for b in bodies)}
        assert readable == cleared, person.name
