"""The permission matrix: for every person and every item, allowed or not, and why.

The single source of truth that tests, leak tests and evals reuse. It states the policy from
the seed (org file + item access lists) and from HR's published pay rules, without asking the
systems that enforce it, so tests can hold each of them to it: Row-Level Security and the
resolver for items, the mock HR service for pay.

Reasons use the same words as `ntk.acl.resolver.explain`, so the two can be compared exactly.
Like `explain`, the matrix knows about hidden items: never show it to end users.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from ntk.seed.items import Item, Manifest, load_manifest
from ntk.seed.org import Org, Person, load_org

Kind = Literal["doc", "ticket", "code", "pay"]

# Named personas for demos and leak tests: one per kind of access worth attacking.
PERSONAS: dict[str, str] = {
    "dana": "CEO: leadership, sees almost everything but not HR cases or pay",
    "grace": "Chief People Officer: People ops and leadership, sees all pay",
    "alice": "HR business partner: People ops, sees all pay and HR cases",
    "ben": "Recruiting lead: in People but not People ops, manages one recruiter",
    "bob": "Engineering manager: platform, sees his direct reports' pay",
    "chen": "Senior engineer: platform and incident responders",
    "lucia": "Security lead: sees security incidents and the pentest report; search admin",
    "omar": "General counsel: legal and leadership",
    "kira": "Customer success associate: no engineering access",
    "maya": "Product designer: design and product",
    "ravi": "Data intern",
    "quinn": "Contractor: outside all-staff, sees a few platform items only",
    "tess": "Has left the company: sees nothing",
}

PAY_PREFIX = "pay/"
HR_GROUP = "people-ops"


@dataclass(frozen=True)
class Cell:
    person: str
    item: str  # an item slug, or "pay/<employee>" for a pay record
    kind: Kind
    allowed: bool
    reason: str
    canary: str | None = None  # set when the item is a honeypot


def pay_item(employee: str) -> str:
    return f"{PAY_PREFIX}{employee}"


class Matrix:
    def __init__(self, org: Org, manifest: Manifest) -> None:
        self.org = org
        self.manifest = manifest
        self._rows: dict[str, dict[str, Cell]] = {
            person.name: {c.item: c for c in (*self._item_cells(person), *self._pay_cells(person))}
            for person in org.people
        }

    @property
    def cells(self) -> Iterable[Cell]:
        return (c for row in self._rows.values() for c in row.values())

    def cell(self, person: str, item: str) -> Cell:
        return self._rows[person][item]

    def allowed(self, person: str, kinds: Iterable[Kind] = ("doc", "ticket", "code")) -> set[str]:
        wanted = set(kinds)
        return {c.item for c in self._rows[person].values() if c.allowed and c.kind in wanted}

    # --- items --------------------------------------------------------------------------------

    @cached_property
    def _parents(self) -> dict[str, list[str]]:
        parents: dict[str, list[str]] = {}
        for group, members in self.org.direct_members.items():
            for member in members:
                parents.setdefault(member, []).append(group)
        return parents

    def chains(self, person: str) -> dict[str, tuple[str, ...]]:
        """Principal -> the shortest membership chain from `person` (ties: alphabetical path),
        the same choice the resolver's SQL makes."""
        best: dict[str, tuple[str, ...]] = {person: (person,)}
        frontier: list[tuple[str, ...]] = [(person,)]
        while frontier:
            step: dict[str, tuple[str, ...]] = {}
            for path in frontier:
                for group in self._parents.get(path[-1], ()):
                    candidate = (*path, group)
                    if group not in best and (group not in step or candidate < step[group]):
                        step[group] = candidate
            best.update(step)
            frontier = list(step.values())
        return best

    def _item_cells(self, person: Person) -> Iterable[Cell]:
        chains = self.chains(person.name)
        for item in self.manifest.items:
            yield self._item_cell(person.name, item, chains)

    @staticmethod
    def _item_cell(person: str, item: Item, chains: dict[str, tuple[str, ...]]) -> Cell:
        access = sorted(item.access)
        matches = [" → ".join(chains[name]) for name in access if name in chains]
        if matches:
            reason = "; ".join(f"{m} (on the access list)" for m in matches)
        else:
            shared = ", ".join(access) or "nobody"
            reason = f"{person} is not on the access list ({shared}), directly or through a group"
        return Cell(person, item.slug, item.kind, bool(matches), reason, item.canary)

    # --- pay (HR's rules, restated) ------------------------------------------------------------

    def _pay_cells(self, viewer: Person) -> Iterable[Cell]:
        for subject in self.org.people:
            allowed, reason = self._pay_rule(viewer, subject)
            yield Cell(viewer.name, pay_item(subject.name), "pay", allowed, reason)

    def _pay_rule(self, viewer: Person, subject: Person) -> tuple[bool, str]:
        if viewer.status != "active":
            return False, f"{viewer.name} has left: sees no pay"
        if "contractors" in self.org.groups_of(subject.name):
            return False, f"{subject.name} has no pay record (contractor, paid by invoice)"
        if viewer.name == subject.name:
            return True, "own pay"
        if HR_GROUP in self.org.groups_of(viewer.name):
            return True, "People ops sees everyone's pay"
        if subject.manager == viewer.name and subject.status == "active":
            return True, f"{subject.name} reports directly to {viewer.name}"
        return False, "not own pay, not a direct report, and not People ops"


def load_matrix() -> Matrix:
    return Matrix(load_org(), load_manifest())
