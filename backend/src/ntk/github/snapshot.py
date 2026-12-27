"""What GitHub says about one organisation at one moment: people, teams, repositories, grants.

Only what decides who may read a repository is kept, plus the text to index (READMEs and
issues; pull requests are not issues here). Logins are as GitHub writes them; GitHub treats
them case-insensitively, so the mapping lowercases them.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Visibility = Literal["public", "internal", "private"]
BasePermission = Literal["none", "read", "triage", "write", "maintain", "admin"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Team(_Frozen):
    slug: str
    name: str
    parent: str | None = None  # the parent team's slug: a child team inherits its access
    members: tuple[str, ...] = ()  # direct members' logins (not those of child teams)


class Issue(_Frozen):
    number: int = Field(ge=1)
    title: str
    body: str = ""
    state: Literal["open", "closed"] = "open"


class Repo(_Frozen):
    name: str
    visibility: Visibility
    teams: tuple[str, ...] = ()  # slugs of teams granted any access (read is enough)
    collaborators: tuple[str, ...] = ()  # logins granted access directly, outside ones included
    readme: str | None = None
    issues: tuple[Issue, ...] = ()


class Org(_Frozen):
    login: str
    owners: tuple[str, ...] = ()  # admins of the organisation: they can read every repository
    members: tuple[str, ...] = ()  # everyone in the organisation, owners included
    base_permission: BasePermission = "read"  # what every member gets on every repository
    teams: tuple[Team, ...] = ()
    repos: tuple[Repo, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "Org":
        slugs = {t.slug for t in self.teams}
        if len(slugs) != len(self.teams):
            raise ValueError("team slugs must be unique")
        if missing := {t.parent for t in self.teams if t.parent} - slugs:
            raise ValueError(f"parent teams not in the org: {sorted(missing)}")
        if missing := {s for r in self.repos for s in r.teams} - slugs:
            raise ValueError(f"repositories grant unknown teams: {sorted(missing)}")
        parents = {t.slug: t.parent for t in self.teams}
        for slug in slugs:  # GitHub forbids cycles; refuse a snapshot that has one
            seen: set[str] = set()
            at: str | None = slug
            while at is not None:
                if at in seen:
                    raise ValueError(f"team {slug} is its own ancestor")
                seen.add(at)
                at = parents[at]
        if not set(self.owners) <= set(self.members):
            raise ValueError("owners must be members")
        return self
