"""The Acme org chart (`data/acme/org.toml`): people, nested groups and reporting lines.

Everything that knows about people (the database seed, the Keycloak realm, the mock HR system)
reads it through `load_org`, which refuses a file with any inconsistency.
"""

import tomllib
from collections import Counter
from collections.abc import Iterable, Mapping
from functools import cached_property
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

REPO_ROOT = Path(__file__).resolve().parents[4]
ORG_FILE = REPO_ROOT / "data" / "acme" / "org.toml"

NAME = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MANAGERS_GROUP = "people-managers"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Company(_Frozen):
    name: str
    email_domain: str = Field(pattern=r"^[a-z0-9.-]+\.[a-z]+$")


class Group(_Frozen):
    name: str = Field(pattern=NAME)
    display_name: str
    subgroups: tuple[str, ...] = ()


class Person(_Frozen):
    name: str = Field(pattern=NAME)
    display_name: str
    title: str
    manager: str | None = None
    groups: tuple[str, ...] = ()
    status: Literal["active", "offboarded"] = "active"


class Org(_Frozen):
    company: Company
    groups: tuple[Group, ...]
    people: tuple[Person, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = _problems(self)
        if problems:
            raise ValueError("org file is inconsistent:\n- " + "\n- ".join(problems))
        return self

    @cached_property
    def person(self) -> Mapping[str, Person]:
        return {p.name: p for p in self.people}

    @cached_property
    def group(self) -> Mapping[str, Group]:
        """Every group by name, the derived `people-managers` included."""
        managers = Group(
            name=MANAGERS_GROUP,
            display_name="People managers",
        )
        return {g.name: g for g in (*self.groups, managers)}

    @cached_property
    def direct_members(self) -> Mapping[str, tuple[str, ...]]:
        """Group name -> its direct members: subgroups first, then people, each sorted."""
        people: dict[str, list[str]] = {name: [] for name in self.group}
        for p in self.people:
            for g in p.groups:
                people[g].append(p.name)
        people[MANAGERS_GROUP] = [p.name for p in self.people if self.reports(p.name)]
        return {
            name: (*sorted(group.subgroups), *sorted(people[name]))
            for name, group in self.group.items()
        }

    def email(self, person: str) -> str:
        return f"{person}@{self.company.email_domain}"

    def reports(self, manager: str) -> tuple[str, ...]:
        """The direct reports of `manager` who still work here."""
        return tuple(p.name for p in self.people if p.manager == manager and p.status == "active")

    def groups_of(self, person: str) -> frozenset[str]:
        """Every group `person` is in, directly or through nesting."""
        parents: dict[str, set[str]] = {}
        for name, members in self.direct_members.items():
            for member in members:
                parents.setdefault(member, set()).add(name)
        found: set[str] = set()
        todo = list(parents.get(person, ()))
        while todo:
            group = todo.pop()
            if group not in found:
                found.add(group)
                todo.extend(parents.get(group, ()))
        return frozenset(found)


def _duplicates(names: Iterable[str]) -> list[str]:
    return sorted(name for name, count in Counter(names).items() if count > 1)


def _problems(org: Org) -> list[str]:
    problems: list[str] = []
    people = {p.name: p for p in org.people}
    groups = {g.name: g for g in org.groups}

    dupes = _duplicates([*(p.name for p in org.people), *(g.name for g in org.groups)])
    problems += [f"name {d!r} is used more than once" for d in dupes]
    if MANAGERS_GROUP in groups:
        problems.append(f"group {MANAGERS_GROUP!r} is derived: don't list it")

    for g in org.groups:
        problems += [
            f"group {g.name!r} nests unknown group {s!r}" for s in g.subgroups if s not in groups
        ]
    problems += _subgroup_cycles(groups)
    # Keycloak groups form a tree: each group may sit inside at most one other group.
    parents = Counter(s for g in org.groups for s in g.subgroups)
    problems += [
        f"group {s!r} is nested in more than one group" for s, n in parents.items() if n > 1
    ]

    for p in org.people:
        problems += [f"{p.name!r} is in unknown group {g!r}" for g in p.groups if g not in groups]
        if p.status == "active" and not p.groups:
            problems.append(f"{p.name!r} is active but in no group")
        if p.status == "offboarded" and p.groups:
            problems.append(f"{p.name!r} has left but is still in groups")
        if p.manager is not None:
            boss = people.get(p.manager)
            if boss is None:
                problems.append(f"{p.name!r} reports to unknown person {p.manager!r}")
            elif boss.status != "active" and p.status == "active":
                problems.append(f"{p.name!r} reports to {p.manager!r}, who has left")
    problems += _manager_cycles(people)
    return problems


def _subgroup_cycles(groups: Mapping[str, Group]) -> list[str]:
    problems = []
    for start in groups:
        todo, seen = list(groups[start].subgroups), set()
        while todo:
            name = todo.pop()
            if name == start:
                problems.append(f"group {start!r} contains itself through nesting")
                break
            if name in groups and name not in seen:
                seen.add(name)
                todo.extend(groups[name].subgroups)
    return problems


def _manager_cycles(people: Mapping[str, Person]) -> list[str]:
    problems = []
    for start in people:
        chain, name = set(), people[start].manager
        while name is not None and name in people and name not in chain:
            if name == start:
                problems.append(f"{start!r} is their own manager through the reporting line")
                break
            chain.add(name)
            name = people[name].manager
    return problems


def parse_org(text: str) -> Org:
    """Parse and validate an org file's text; raises `pydantic.ValidationError` if invalid."""
    return Org.model_validate(tomllib.loads(text))


def load_org(path: Path = ORG_FILE) -> Org:
    return parse_org(path.read_text(encoding="utf-8"))
