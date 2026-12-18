"""Hypothesis: for any small org, nesting and loops included, RLS and the resolver agree with a
plain reference implementation, and adding a membership never takes access away."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from uuid import UUID

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ntk.acl.resolver import principals_of
from tests.builders import Conn, add_member, grant, make_doc, make_group, make_user
from tests.roles import seen_by


@dataclass
class World:
    users: list[str]
    groups: list[str]
    edges: set[tuple[str, str]]  # (group, member); members may be users or groups, loops allowed
    access: list[set[str]]  # per document: who it's shared with
    ids: dict[str, UUID] = field(default_factory=dict)

    def principals(self, user: str) -> set[str]:
        """Reference: the user plus every group reachable upward, by plain graph search."""
        found, todo = {user}, [user]
        while todo:
            member = todo.pop()
            for group, m in self.edges:
                if m == member and group not in found:
                    found.add(group)
                    todo.append(group)
        return found

    def visible(self, user: str) -> set[str]:
        mine = self.principals(user)
        return {f"doc-{n}" for n, shared in enumerate(self.access) if shared & mine}

    def build(self, db: Conn) -> None:
        self.ids = {u: make_user(db, u) for u in self.users}
        self.ids |= {g: make_group(db, g) for g in self.groups}
        for group, member in sorted(self.edges):
            add_member(db, self.ids[group], self.ids[member])
        for n, shared in enumerate(self.access):
            doc = make_doc(db, f"doc-{n}")
            for name in sorted(shared):
                grant(db, doc, self.ids[name])


@st.composite
def worlds(draw: st.DrawFn) -> World:
    users = [f"user-{i}" for i in range(draw(st.integers(1, 4)))]
    groups = [f"group-{i}" for i in range(draw(st.integers(0, 5)))]
    edges: set[tuple[str, str]] = set()
    if groups:
        pair = st.tuples(st.sampled_from(groups), st.sampled_from(users + groups))
        edges = draw(st.sets(pair.filter(lambda e: e[0] != e[1]), max_size=12))
    access = draw(st.lists(st.sets(st.sampled_from(users + groups), max_size=3), max_size=6))
    return World(users, groups, edges, access)


CHECKS = settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


@contextmanager
def _in_world(db: Conn, world: World) -> Iterator[None]:
    with db.transaction(force_rollback=True):
        world.build(db)
        yield


@CHECKS
@given(world=worlds())
def test_rls_and_the_resolver_match_the_reference(db: Conn, world: World) -> None:
    with _in_world(db, world):
        for user in world.users:
            assert set(principals_of(db, user)) == world.principals(user)
            assert seen_by(db, world.ids[user]) == world.visible(user)
        assert seen_by(db, None) == set()


@CHECKS
@given(world=worlds(), extra=st.tuples(st.integers(0, 4), st.integers(0, 8)))
def test_adding_a_membership_never_takes_access_away(
    db: Conn, world: World, extra: tuple[int, int]
) -> None:
    if not world.groups:
        return
    names = world.users + world.groups
    group, member = world.groups[extra[0] % len(world.groups)], names[extra[1] % len(names)]
    if group == member or (group, member) in world.edges:
        return
    with _in_world(db, world):
        before = {u: seen_by(db, world.ids[u]) for u in world.users}
        add_member(db, world.ids[group], world.ids[member])
        for user in world.users:
            assert before[user] <= seen_by(db, world.ids[user])


@CHECKS
@given(world=worlds(), data=st.data())
def test_narrowing_to_listed_groups_matches_the_reference_and_never_widens(
    db: Conn, world: World, data: st.DataObject
) -> None:
    listed = data.draw(
        st.sets(st.sampled_from(world.groups), max_size=len(world.groups))
        if world.groups
        else st.just(set())
    )
    unknown = data.draw(st.sets(st.sampled_from(["ghost", "admin", "all-staff"]), max_size=2))
    with _in_world(db, world):
        for user in world.users:
            narrowed = seen_by(db, world.ids[user], groups=sorted(listed | unknown))
            keep = {user} | (world.principals(user) & (listed | unknown))
            expected = {f"doc-{n}" for n, shared in enumerate(world.access) if shared & keep}
            assert narrowed == expected
            assert narrowed <= world.visible(user)  # a token can only remove access
