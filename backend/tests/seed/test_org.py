"""The Acme org file: its key facts, and every rule that keeps an org file consistent."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from ntk.seed.org import MANAGERS_GROUP, Org, load_org
from tests.builders import org_data

ACME = load_org()


def test_acme_has_about_forty_people_in_nested_teams() -> None:
    assert 35 <= len(ACME.people) <= 45
    assert ACME.groups_of("chen") >= {"platform", "engineering", "all-staff"}


@pytest.mark.parametrize(
    ("person", "groups"),
    [
        ("alice", {"people-ops", "people", "all-staff"}),
        ("bob", {"platform", "engineering", "all-staff", MANAGERS_GROUP}),
        ("quinn", {"contractors"}),  # contractors are not staff
        ("ravi", {"data", "engineering", "all-staff", "interns"}),
        ("tess", set()),  # left the company
    ],
)
def test_personas_are_in_exactly_these_groups(person: str, groups: set[str]) -> None:
    assert ACME.groups_of(person) == groups


def test_people_managers_are_exactly_those_with_active_reports() -> None:
    managers = set(ACME.direct_members[MANAGERS_GROUP])
    assert managers == {p.name for p in ACME.people if ACME.reports(p.name)}
    assert {"dana", "bob", "jonas"} <= managers
    assert "chen" not in managers


def test_emails_use_the_company_domain() -> None:
    assert ACME.email("alice") == "alice@acme.test"


def test_the_minimal_org_is_valid() -> None:
    org = Org.model_validate(org_data())
    assert org.groups_of("worker") == {"team", "everyone"}


def _set(path: tuple[str | int, ...], value: Any) -> Callable[[dict[str, Any]], None]:
    def change(data: dict[str, Any]) -> None:
        target: Any = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return change


def _add_person(**fields: Any) -> Callable[[dict[str, Any]], None]:
    def change(data: dict[str, Any]) -> None:
        data["people"].append({"display_name": "X", "title": "X", **fields})

    return change


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        (_set(("people", 1, "manager"), "ghost"), "reports to unknown person 'ghost'"),
        (_set(("people", 0, "manager"), "worker"), "own manager"),
        (_set(("people", 1, "groups"), ["nowhere"]), "in unknown group 'nowhere'"),
        (_set(("people", 1, "groups"), []), "active but in no group"),
        (_set(("groups", 1, "subgroups"), ["everyone"]), "contains itself"),
        (_set(("groups", 0, "subgroups"), ["missing"]), "nests unknown group 'missing'"),
        (
            lambda d: d["groups"].append(
                {"name": "other", "display_name": "O", "subgroups": ["team"]}
            ),
            "'team' is nested in more than one group",
        ),
        (_set(("groups", 1, "name"), "boss"), "'boss' is used more than once"),
        (_add_person(name="gone", status="offboarded", groups=["team"]), "left but is still"),
        (_set(("people", 0, "status"), "offboarded"), "who has left"),
        (
            lambda d: d["groups"].append({"name": MANAGERS_GROUP, "display_name": "M"}),
            "is derived",
        ),
        (_set(("people", 1, "name"), "Not Valid"), "String should match pattern"),
        (_set(("people", 1, "nickname"), "x"), "Extra inputs are not permitted"),
    ],
)
def test_an_inconsistent_org_is_refused(
    change: Callable[[dict[str, Any]], None], complaint: str
) -> None:
    data = org_data()
    change(data)
    with pytest.raises(ValidationError, match=complaint):
        Org.model_validate(data)
