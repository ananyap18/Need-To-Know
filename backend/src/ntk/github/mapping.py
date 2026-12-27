"""GitHub's read access, as NeedToKnow groups and access lists (D-059).

Who may read a repository, by GitHub's rules:
- public: anyone. Its items go to `gh-public`, which the writer fills with every user.
- internal: every member of the organisation.
- private: the organisation's owners; every member if the base permission isn't "none"; the
  teams granted access, and the members of their child teams (a child team inherits its
  parent's access); and collaborators granted access directly, outside collaborators included.
A repository's README and issues get its access list. Groups are prefixed `gh-<org>-` so they
can never collide with another source's groups; their members are GitHub logins, linked to
NeedToKnow users by the writer.
"""

import re
from dataclasses import dataclass

from ntk.github.snapshot import Org, Repo

PUBLIC = "gh-public"


def name(*parts: str) -> str:
    """A principal or slug name: lowercase letters and digits, single hyphens."""
    text = "-".join(parts).lower()
    return "-".join(p for p in re.split(r"[^a-z0-9]+", text) if p)


@dataclass(frozen=True)
class Group:
    name: str
    display_name: str
    users: tuple[str, ...]  # lowercase logins
    groups: tuple[str, ...]  # member groups (child teams)


@dataclass(frozen=True)
class Doc:
    slug: str
    kind: str  # "doc" (README) or "ticket" (issue)
    title: str
    body: str
    source_uri: str
    users: tuple[str, ...]  # lowercase logins with direct access
    groups: tuple[str, ...]  # group names with access


@dataclass(frozen=True)
class Mapped:
    groups: tuple[Group, ...]
    docs: tuple[Doc, ...]


def owners_group(org: Org) -> str:
    return name("gh", org.login, "owners")


def members_group(org: Org) -> str:
    return name("gh", org.login, "members")


def team_group(org: Org, slug: str) -> str:
    return name("gh", org.login, "team", slug)


def _unique(names: list[str], what: str) -> None:
    """Refuse two GitHub names that map to one of ours: merging them would mix their access."""
    if len(set(names)) != len(names):
        dupes = sorted({n for n in names if names.count(n) > 1})
        raise ValueError(f"{what} collide as names: {dupes}")


def _logins(logins: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted({login.lower() for login in logins}))


def groups(org: Org) -> tuple[Group, ...]:
    found = [
        Group(owners_group(org), f"{org.login} owners (GitHub)", _logins(org.owners), ()),
        Group(members_group(org), f"{org.login} members (GitHub)", _logins(org.members), ()),
    ]
    for team in sorted(org.teams, key=lambda t: t.slug):
        children = sorted(team_group(org, t.slug) for t in org.teams if t.parent == team.slug)
        found.append(
            Group(
                team_group(org, team.slug),
                f"{org.login}/{team.name} (GitHub team)",
                _logins(team.members),
                tuple(children),
            )
        )
    _unique([g.name for g in found], "team slugs")  # e.g. teams "ops_core" and "ops-core"
    return tuple(found)


def readers(org: Org, repo: Repo) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(logins, group names) that may read `repo`."""
    if repo.visibility == "public":
        return (), (PUBLIC,)
    if repo.visibility == "internal":
        return (), (members_group(org),)
    found = {owners_group(org)} | {team_group(org, s) for s in repo.teams}
    if org.base_permission != "none":
        found.add(members_group(org))
    return _logins(repo.collaborators), tuple(sorted(found))


def docs(org: Org) -> tuple[Doc, ...]:
    found: list[Doc] = []
    for repo in sorted(org.repos, key=lambda r: r.name):
        users, groups_ = readers(org, repo)
        base = f"https://github.com/{org.login}/{repo.name}"
        if repo.readme is not None:
            found.append(
                Doc(
                    name("gh", org.login, repo.name, "readme"),
                    "doc",
                    f"{repo.name}: README",
                    repo.readme,
                    f"{base}#readme",
                    users,
                    groups_,
                )
            )
        for issue in sorted(repo.issues, key=lambda i: i.number):
            found.append(
                Doc(
                    name("gh", org.login, repo.name, "issue", str(issue.number)),
                    "ticket",
                    f"{repo.name}#{issue.number}: {issue.title}",
                    f"# {issue.title}\n\nState: {issue.state}.\n\n{issue.body}".rstrip() + "\n",
                    f"{base}/issues/{issue.number}",
                    users,
                    groups_,
                )
            )
    _unique([d.slug for d in found], "repository names")  # e.g. repositories "a.b" and "a-b"
    return tuple(found)


def map_org(org: Org) -> Mapped:
    return Mapped(groups(org), docs(org))


def readable(mapped: Mapped, login: str, public: bool = True) -> set[str]:
    """The slugs `login` may read by GitHub's rules, resolving groups as the database does
    (user -> groups -> the groups those are members of). For checks and evals: access itself
    is always decided by Row-Level Security over what the sync wrote."""
    login = login.lower()
    reach = {g.name for g in mapped.groups if login in g.users}
    while True:
        more = {g.name for g in mapped.groups if set(g.groups) & reach} - reach
        if not more:
            break
        reach |= more
    if public:
        reach.add(PUBLIC)
    return {d.slug for d in mapped.docs if login in d.users or set(d.groups) & reach}
