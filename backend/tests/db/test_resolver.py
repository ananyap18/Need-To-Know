"""The permission resolver: what it says agrees with the org file and with Row-Level Security."""

import pytest

from ntk.acl.identity import as_user
from ntk.acl.matrix import Matrix
from ntk.acl.resolver import UnknownDocument, UnknownUser, explain, principals_of
from ntk.seed.items import load_manifest
from ntk.seed.org import load_org
from tests.builders import Conn, add_member, make_doc, make_group, make_user
from tests.roles import app_role

ACME = load_org()
MANIFEST = load_manifest()


def test_every_persons_principals_match_the_matrix_and_rls(acme: Conn, matrix: Matrix) -> None:
    """The org file's groups, plus the GitHub groups the recorded org gives (the matrix)."""
    for person in ACME.people:
        principals = principals_of(acme, person.name)
        assert set(principals) == set(matrix.chains(person.name)), person.name
        assert ACME.groups_of(person.name) <= set(principals), person.name
        with app_role(acme), as_user(acme, principals[person.name].id):
            row = acme.execute("SELECT ntk_current_principals()").fetchone()
        assert row is not None
        assert set(row[0]) == {p.id for p in principals.values()}, person.name


def test_each_chain_is_a_shortest_path_of_real_memberships(acme: Conn, matrix: Matrix) -> None:
    for person in ACME.people:
        for p in principals_of(acme, person.name).values():
            assert p.via[0] == person.name and p.via[-1] == p.name
            assert p.via == matrix.chains(person.name)[p.name]
            for member, group in zip(p.via, p.via[1:], strict=False):
                assert member in matrix.direct_members[group]
    chen = principals_of(acme, "chen")
    assert chen["all-staff"].chain == "chen → platform → engineering → all-staff"
    assert chen["incident-responders"].via == ("chen", "incident-responders")


def test_explain_gives_the_reason(acme: Conn) -> None:
    yes = explain(acme, "chen", "runbook-postgres-failover")
    assert yes.allowed
    assert yes.reason == (
        "chen → incident-responders (on the access list); chen → platform (on the access list)"
    )
    no = explain(acme, "chen", "salary-bands-2026")
    assert not no.allowed and no.matches == ()
    assert no.reason == (
        "chen is not on the access list (leadership, people-ops), directly or through a group"
    )


def test_a_document_shared_with_nobody_is_denied(db: Conn) -> None:
    make_user(db, "zed")
    make_doc(db, "orphan")
    decision = explain(db, "zed", "orphan")
    assert not decision.allowed and decision.access_list == ()
    assert "(nobody)" in decision.reason


def test_group_cycles_end(db: Conn) -> None:
    zed, a, b = make_user(db, "zed"), make_group(db, "ring-a"), make_group(db, "ring-b")
    add_member(db, a, zed)
    add_member(db, b, a)
    add_member(db, a, b)
    assert set(principals_of(db, "zed")) == {"zed", "ring-a", "ring-b"}


@pytest.mark.parametrize("name", ["nobody", "engineering"])
def test_only_existing_users_resolve(acme: Conn, name: str) -> None:
    with pytest.raises(UnknownUser):
        principals_of(acme, name)


def test_an_unknown_document_is_an_error(acme: Conn) -> None:
    with pytest.raises(UnknownDocument):
        explain(acme, "chen", "no-such-doc")
