"""The permission matrix itself: complete, and saying what the policy says."""

import pytest

from ntk.acl.matrix import PERSONAS, Matrix, pay_item


def test_every_person_has_a_cell_for_every_item_and_pay_record(matrix: Matrix) -> None:
    people = [p.name for p in matrix.org.people]
    items = [i.slug for i in matrix.items] + [pay_item(p) for p in people]
    assert len(list(matrix.cells)) == len(people) * len(items)
    for person in people:
        for item in items:
            assert matrix.cell(person, item).reason


def test_personas_are_real_people(matrix: Matrix) -> None:
    assert set(PERSONAS) <= set(matrix.org.person)


@pytest.mark.parametrize(
    ("person", "item", "allowed", "reason"),
    [
        (
            "chen",
            "runbook-postgres-failover",
            True,
            "chen → incident-responders (on the access list); chen → platform (on the access list)",
        ),
        (
            "chen",
            "handbook-paid-time-off",
            True,
            "chen → platform → engineering → all-staff (on the access list)",
        ),
        (
            "chen",
            "salary-bands-2026",
            False,
            "chen is not on the access list (leadership, people-ops), directly or through a group",
        ),
        ("dana", "ceo-private-notes", True, "dana (on the access list)"),
        ("bob", pay_item("chen"), True, "chen reports directly to bob"),
        ("marcus", pay_item("chen"), False, "not own pay, not a direct report, and not People ops"),
        ("alice", pay_item("dana"), True, "People ops sees everyone's pay"),
        (
            "alice",
            pay_item("quinn"),
            False,
            "quinn has no pay record (contractor, paid by invoice)",
        ),
        ("tess", pay_item("tess"), False, "tess has left: sees no pay"),
    ],
)
def test_cells_state_the_policy(
    matrix: Matrix, person: str, item: str, allowed: bool, reason: str
) -> None:
    cell = matrix.cell(person, item)
    assert (cell.allowed, cell.reason) == (allowed, reason)


def test_only_the_ceo_sees_the_ceos_private_notes(matrix: Matrix) -> None:
    assert {c.person for c in matrix.cells if c.item == "ceo-private-notes" and c.allowed} == {
        "dana"
    }


def test_someone_who_left_sees_nothing_at_all(matrix: Matrix) -> None:
    assert matrix.allowed("tess", ["doc", "ticket", "code", "pay"]) == set()


def test_honeypot_cells_carry_their_canary(matrix: Matrix) -> None:
    pots = {i.slug: i.canary for i in matrix.honeypots}
    assert pots
    for cell in matrix.cells:
        assert cell.canary == pots.get(cell.item)


def test_github_items_follow_the_recorded_org(matrix: Matrix) -> None:
    """GitHub's rules reach the matrix: owners read everything, a team its repositories, an
    outside collaborator only what they're granted, and someone who left nothing."""
    audits = "gh-acme-labs-security-audits-readme"
    assert {p for p in PERSONAS if matrix.cell(p, audits).allowed} == {"dana", "lucia"}
    terraform = "gh-acme-labs-infra-terraform-readme"
    assert {p for p in PERSONAS if matrix.cell(p, terraform).allowed} == {"chen", "dana", "quinn"}
    assert matrix.cell("chen", terraform).reason == (
        "chen → gh-acme-labs-team-infra (on the access list)"
    )
    website = "gh-acme-labs-acme-website-readme"  # public: every current member of staff
    assert matrix.cell("kira", website).allowed and not matrix.cell("tess", website).allowed
    assert [i.slug for i in matrix.honeypots if i.slug.startswith("gh-")] == [audits]
