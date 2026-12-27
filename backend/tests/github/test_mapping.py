"""GitHub's read rules, as the mapping turns them into groups and access lists."""

import pytest
from pydantic import ValidationError

from ntk.github.mapping import PUBLIC, Mapped, map_org, name
from ntk.github.snapshot import Org


def readable(mapped: Mapped, login: str, public: bool = True) -> set[str]:
    """The docs `login` may read, resolving groups as the database does (user -> groups ->
    the groups those are members of)."""
    reach = {g.name for g in mapped.groups if login in g.users}
    while True:
        more = {g.name for g in mapped.groups if set(g.groups) & reach} - reach
        if not more:
            break
        reach |= more
    if public:
        reach.add(PUBLIC)
    return {d.slug for d in mapped.docs if login in d.users or set(d.groups) & reach}


def org(base: str = "read") -> Org:
    return Org.model_validate(
        {
            "login": "Acme-Labs",
            "owners": ["Olga"],
            "members": ["Olga", "pat", "kim", "lee", "ned"],
            "base_permission": base,
            "teams": [
                {"slug": "eng", "name": "Engineering", "members": ["pat"]},
                {"slug": "eng-infra", "name": "Infra", "parent": "eng", "members": ["kim"]},
                {"slug": "design", "name": "Design", "members": ["lee"]},
            ],
            "repos": [
                {"name": "site", "visibility": "public", "readme": "Hello"},
                {"name": "handbook", "visibility": "internal", "readme": "Rules"},
                {
                    "name": "core",
                    "visibility": "private",
                    "teams": ["eng"],
                    "readme": "Core",
                    "issues": [{"number": 7, "title": "Bug", "body": "Crash"}],
                },
                {"name": "terraform", "visibility": "private", "teams": ["eng-infra"]},
                {
                    "name": "Secret.Plans",
                    "visibility": "private",
                    "collaborators": ["Vendor-Vic"],
                    "readme": "Plans",
                },
            ],
        }
    )


CORE = {"gh-acme-labs-core-readme", "gh-acme-labs-core-issue-7"}
OPEN = {"gh-acme-labs-site-readme", "gh-acme-labs-handbook-readme"}
PLANS = {"gh-acme-labs-secret-plans-readme"}


@pytest.mark.parametrize(
    ("base", "login", "expected"),
    [
        # an owner reads every repository, whatever the grants
        ("none", "olga", OPEN | CORE | PLANS),
        # with base permission "read", every member reads every repository
        ("read", "ned", OPEN | CORE | PLANS),
        # with "none", a member reads only public and internal ones, plus their teams'
        ("none", "ned", OPEN),
        ("none", "pat", OPEN | CORE),
        # a child team inherits its parent's access
        ("none", "kim", OPEN | CORE),
        ("none", "lee", OPEN),
        # an outside collaborator: what they're granted and public repositories, not internal
        ("none", "vendor-vic", {"gh-acme-labs-site-readme"} | PLANS),
        ("read", "vendor-vic", {"gh-acme-labs-site-readme"} | PLANS),
        # a stranger reads public repositories only
        ("read", "someone", {"gh-acme-labs-site-readme"}),
    ],
)
def test_who_reads_what_follows_githubs_rules(base: str, login: str, expected: set[str]) -> None:
    assert readable(map_org(org(base)), login) == expected


def test_a_parent_team_does_not_inherit_a_child_teams_access() -> None:
    mapped = map_org(org("none"))
    terraform = {d.slug for d in mapped.docs if d.slug.startswith("gh-acme-labs-terraform")}
    assert terraform == set()  # no README, no issues: nothing to index
    eng = next(g for g in mapped.groups if g.name == "gh-acme-labs-team-eng")
    assert eng.groups == ("gh-acme-labs-team-eng-infra",) and eng.users == ("pat",)


def test_names_are_principal_safe_and_issues_carry_their_text() -> None:
    assert name("gh", "Acme_Labs", "Secret.Plans", "readme") == "gh-acme-labs-secret-plans-readme"
    issue = next(d for d in map_org(org()).docs if d.slug == "gh-acme-labs-core-issue-7")
    assert issue.kind == "ticket" and "Crash" in issue.body and "State: open." in issue.body
    assert issue.source_uri == "https://github.com/Acme-Labs/core/issues/7"


def test_colliding_repository_names_are_refused() -> None:
    raw = org().model_dump()
    raw["repos"] = [*raw["repos"], {"name": "secret-plans", "visibility": "private", "readme": "x"}]
    with pytest.raises(ValueError, match="collide"):
        map_org(Org.model_validate(raw))


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (
            {
                "teams": [
                    {"slug": "a", "name": "A", "parent": "b"},
                    {"slug": "b", "name": "B", "parent": "a"},
                ],
                "repos": [],
            },
            "own ancestor",
        ),
        ({"teams": [{"slug": "a", "name": "A", "parent": "zzz"}]}, "parent teams"),
        ({"repos": [{"name": "r", "visibility": "private", "teams": ["zzz"]}]}, "unknown teams"),
        ({"owners": ["stranger"]}, "owners must be members"),
    ],
)
def test_inconsistent_snapshots_are_refused(change: dict[str, object], error: str) -> None:
    raw = {**org().model_dump(), **change}
    with pytest.raises(ValidationError, match=error):
        Org.model_validate(raw)
