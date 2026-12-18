"""Who sees whose pay through the HR API: self, People ops, and managers for direct reports."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from mockhr.app import Settings
from mockhr.directory import load_directory
from mockhr.pay import BANDS, pay_for
from tests.mockhr.conftest import Token

DIRECTORY = load_directory(Settings().org_file)
ON_PAYROLL = {name for name, e in DIRECTORY.items() if pay_for(e) is not None}


@pytest.mark.parametrize(
    ("viewer", "subject", "allowed"),
    [
        ("chen", "chen", True),  # your own
        ("alice", "dana", True),  # People ops sees everyone
        ("carmen", "tess", True),  # ... including people who have left
        ("grace", "marcus", True),
        ("bob", "chen", True),  # a manager sees direct reports
        ("ben", "devi", True),
        ("marcus", "chen", False),  # but not skip-level reports
        ("chen", "bob", False),  # not your manager's
        ("chen", "fatima", False),  # not a peer's
        ("ben", "chen", False),  # recruiting is in People but isn't People ops
        ("dana", "alice", False),  # the CEO isn't HR either
        ("tess", "tess", False),  # someone who has left sees nothing
        ("bob", "quinn", False),  # contractors have no pay record
        ("alice", "nobody", False),  # unknown employee
    ],
)
def test_pay_is_shown_only_when_the_rules_allow(
    hr: TestClient, token: Token, viewer: str, subject: str, allowed: bool
) -> None:
    response = hr.get(f"/pay/{subject}", headers={"Authorization": f"Bearer {token(viewer)}"})
    if allowed:
        assert response.status_code == 200
        assert response.json()["employee"] == subject
    else:
        assert response.status_code == 404
        assert response.json() == {"detail": "Not found"}  # same as "doesn't exist"


def test_listing_shows_exactly_what_each_person_may_see(
    pay_seen_by: Callable[[str], set[str]],
) -> None:
    assert pay_seen_by("bob") == {"bob", "chen", "fatima", "gabriel"}  # quinn: contractor
    assert pay_seen_by("chen") == {"chen"}
    assert pay_seen_by("alice") == pay_seen_by("grace") == ON_PAYROLL
    assert pay_seen_by("tess") == set()
    assert pay_seen_by("someone-we-never-employed") == set()


def test_every_payroll_record_is_consistent_with_its_band() -> None:
    for employee in DIRECTORY.values():
        record = pay_for(employee)
        if record is None:
            continue
        low, high, _ = BANDS[record.level]
        assert low <= record.base_pay <= high, employee.name
        assert record.ctc == record.base_pay + record.bonus_target + record.benefits
        assert pay_for(employee) == record  # stable across calls
