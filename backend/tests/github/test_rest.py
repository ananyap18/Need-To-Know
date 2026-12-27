"""Snapshots built from GitHub-shaped REST responses: the recorded Acme Labs org."""

import base64
from typing import Any

import pytest

from ntk.github.mapping import Mapped, map_org
from ntk.github.rest import NotFound, fixture, snapshot
from ntk.seed.org import REPO_ROOT
from tests.github.access import readable

ACME_LABS = REPO_ROOT / "data" / "github" / "acme-labs.json"


@pytest.fixture(scope="module")
def mapped() -> Mapped:
    return map_org(snapshot("acme-labs", fixture(ACME_LABS)))


def test_the_snapshot_reads_every_part_of_the_org() -> None:
    org = snapshot("acme-labs", fixture(ACME_LABS))
    assert org.owners == ("dwhitfield",)
    assert org.base_permission == "none"
    assert {t.slug: t.parent for t in org.teams}["infra"] == "platform"
    repos = {r.name: r for r in org.repos}
    assert repos["infra-terraform"].teams == ("infra",)
    assert repos["infra-terraform"].collaborators == ("quinn-contracts",)
    assert set(repos["design-system"].teams) == {"design", "engineering"}
    assert "600 requests a minute" in (repos["platform-api"].readme or "")
    # pull requests come back from the issues list too; they aren't indexed as issues
    assert [i.number for i in repos["platform-api"].issues] == [12, 13]
    assert repos["platform-api"].issues[1].state == "closed"


def slugs(repo: str, *issues: int) -> set[str]:
    return {f"gh-acme-labs-{repo}-readme"} | {f"gh-acme-labs-{repo}-issue-{n}" for n in issues}


SITE = slugs("acme-website", 1)
HANDBOOK = slugs("engineering-handbook")
PLATFORM = slugs("platform-api", 12, 13)
TERRAFORM = slugs("infra-terraform", 3)
AUDITS = slugs("security-audits")
DESIGN = slugs("design-system")
DATA = slugs("data-pipelines", 5)
EVERYTHING = SITE | HANDBOOK | PLATFORM | TERRAFORM | AUDITS | DESIGN | DATA


@pytest.mark.parametrize(
    ("login", "expected"),
    [
        ("dwhitfield", EVERYTHING),  # the owner
        # platform is a child of engineering, infra of platform: each inherits upward grants
        ("btanaka", SITE | HANDBOOK | PLATFORM | DESIGN),
        ("chenwei", SITE | HANDBOOK | PLATFORM | TERRAFORM | DESIGN),
        ("lferreira", SITE | HANDBOOK | AUDITS),
        ("riyer", SITE | HANDBOOK | DATA),
        ("mgoldberg", SITE | HANDBOOK | DESIGN),
        ("ghost-gina", SITE | HANDBOOK),  # a member in no team, with base permission "none"
        ("quinn-contracts", SITE | TERRAFORM),  # an outside collaborator: not internal repos
        ("stranger", SITE),
    ],
)
def test_each_login_reads_what_github_grants(
    mapped: Mapped, login: str, expected: set[str]
) -> None:
    assert readable(mapped, login) == expected


def test_a_repository_with_no_readme_has_none() -> None:
    def get(path: str) -> Any:
        if path.endswith("/readme"):
            raise NotFound(path)
        return fixture(ACME_LABS)(path)

    org = snapshot("acme-labs", get)
    assert all(r.readme is None for r in org.repos)


def test_a_readme_that_isnt_base64_text_is_refused() -> None:
    bad = base64.b64encode(b"\xff\xfe").decode()

    def get(path: str) -> Any:
        if path.endswith("/readme"):
            return {"encoding": "base64", "content": bad}
        return fixture(ACME_LABS)(path)

    with pytest.raises(ValueError, match="UTF-8"):
        snapshot("acme-labs", get)


def test_the_fixture_answers_404_for_paths_it_never_recorded() -> None:
    with pytest.raises(NotFound):
        fixture(ACME_LABS)("/orgs/acme-labs/hooks")
