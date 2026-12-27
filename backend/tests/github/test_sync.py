"""The GitHub sync: what it writes is exactly what GitHub grants, as RLS enforces it, and
changes on GitHub (a removal above all) reach the database on the next sync."""

from collections.abc import Callable
from uuid import UUID

import psycopg
import pytest

from ntk.github.mapping import map_org
from ntk.github.rest import fixture, snapshot
from ntk.github.snapshot import Org
from ntk.github.sync import Changes, SyncError, link_accounts, load_accounts, sync
from ntk.ingest.embedding import make_embedder
from ntk.seed.org import REPO_ROOT
from tests.builders import Conn, add_member, grant, make_doc, make_group, make_user
from tests.github.access import readable
from tests.roles import seen_by

DATA = REPO_ROOT / "data" / "github"
ACCOUNTS = load_accounts(DATA / "accounts.toml")
EMBEDDER = make_embedder("fake")


def acme_labs() -> Org:
    return snapshot("acme-labs", fixture(DATA / "acme-labs.json"))


def edit(org: Org, **changes: object) -> Org:
    return Org.model_validate({**org.model_dump(), **changes})


@pytest.fixture
def people(db: Conn) -> dict[str, UUID]:
    """Everyone the accounts file links, plus someone with no GitHub account."""
    ids = {name: make_user(db, name) for name in [*ACCOUNTS.values(), "nadia"]}
    link_accounts(db, ACCOUNTS)
    return ids


Run = Callable[[Org], Changes]
Run3 = Callable[..., tuple[int, str, str]]


@pytest.fixture
def run(db: Conn, people: dict[str, UUID]) -> Run:
    return lambda org: sync(db, org, EMBEDDER)


def gh_seen(db: Conn, user: UUID, groups: list[str] | None = None) -> set[str]:
    return {s for s in seen_by(db, user, groups=groups) if s.startswith("gh-")}


def test_each_user_sees_exactly_what_github_grants_their_login(
    db: Conn, people: dict[str, UUID], run: Run
) -> None:
    org = acme_labs()
    run(org)
    mapped = map_org(org)
    for login, user in ACCOUNTS.items():
        assert gh_seen(db, people[user]) == readable(mapped, login), login
    # no GitHub account: public repositories only
    assert gh_seen(db, people["nadia"]) == readable(mapped, "nobody-here")
    assert seen_by(db, None) == set()


def test_a_second_sync_changes_nothing(run: Run) -> None:
    first = run(acme_labs())
    assert first.docs_added == 12 and first.chunks > 0
    assert run(acme_labs()).total() == 0


def test_leaving_a_team_removes_its_repositories_on_the_next_sync(
    db: Conn, people: dict[str, UUID], run: Run
) -> None:
    org = acme_labs()
    run(org)
    assert "gh-acme-labs-infra-terraform-readme" in gh_seen(db, people["chen"])
    teams = [
        {**t.model_dump(), "members": [m for m in t.members if m != "chenwei"]} for t in org.teams
    ]
    changes = run(edit(org, teams=teams))
    assert changes.members_removed >= 1
    assert gh_seen(db, people["chen"]) == readable(map_org(edit(org, teams=teams)), "chenwei")
    assert "gh-acme-labs-infra-terraform-readme" not in gh_seen(db, people["chen"])


def test_a_removed_collaborator_and_a_deleted_repository_take_their_access_with_them(
    db: Conn, people: dict[str, UUID], run: Run
) -> None:
    org = acme_labs()
    run(org)
    repos = [
        {**r.model_dump(), "collaborators": []} for r in org.repos if r.name != "security-audits"
    ]
    changes = run(edit(org, repos=repos))
    assert changes.docs_removed == 1
    assert gh_seen(db, people["quinn"]) == {
        "gh-acme-labs-acme-website-readme",
        "gh-acme-labs-acme-website-issue-1",
    }
    assert not any("security-audits" in s for s in seen_by(db, people["dana"]))
    assert db.execute(
        "SELECT count(*) FROM chunk c JOIN document d ON d.id = c.document_id "
        "WHERE d.slug LIKE 'gh-acme-labs-security-audits%%'"
    ).fetchone() == (0,)


def test_an_unlinked_login_loses_everything_it_was_given(
    db: Conn, people: dict[str, UUID], run: Run
) -> None:
    run(acme_labs())
    link_accounts(db, {k: v for k, v in ACCOUNTS.items() if v != "lucia"})
    run(acme_labs())
    assert gh_seen(db, people["lucia"]) == readable(map_org(acme_labs()), "nobody-here")


def test_changed_text_reembeds_only_that_document(db: Conn, run: Run) -> None:
    org = acme_labs()
    run(org)
    repos = [
        {**r.model_dump(), "readme": "# platform-api\n\nRate limit: 900 a minute.\n"}
        if r.name == "platform-api"
        else r.model_dump()
        for r in org.repos
    ]
    changes = run(edit(org, repos=repos))
    assert (changes.docs_changed, changes.docs_added, changes.chunks) == (1, 0, 1)
    assert changes.access_added == changes.access_removed == 0


def test_token_narrowing_keeps_github_access(db: Conn, people: dict[str, UUID], run: Run) -> None:
    """Keycloak tokens never list GitHub teams; a token with no groups still keeps them."""
    run(acme_labs())
    assert gh_seen(db, people["chen"], groups=[]) == gh_seen(db, people["chen"])


def other_org(repo: str) -> Org:
    """Org "acme": its names start like acme-labs' ("gh-acme-...")."""
    return Org.model_validate(
        {
            "login": "acme",
            "owners": ["dwhitfield"],
            "members": ["dwhitfield"],
            "teams": [{"slug": "labs", "name": "Labs", "members": ["dwhitfield"]}],
            "repos": [{"name": repo, "visibility": "private", "teams": ["labs"], "readme": "x"}],
        }
    )


def test_syncing_one_org_never_touches_another(db: Conn, run: Run) -> None:
    run(other_org("website"))
    run(acme_labs())
    assert run(edit(acme_labs(), repos=[], teams=[])).total() > 0
    # acme-labs is now empty, and acme's groups and documents are as acme's sync left them
    assert run(other_org("website")).total() == 0
    assert seen_by(db, None) == set()


def test_a_look_alike_slug_from_another_org_is_refused(run: Run) -> None:
    run(acme_labs())
    # acme's "labs-platform-api" and acme-labs' "platform-api" map to the same slugs
    with pytest.raises(SyncError, match="another source"):
        run(other_org("labs-platform-api"))


def test_a_name_held_by_another_source_is_refused(db: Conn, run: Run) -> None:
    make_group(db, "gh-acme-labs-owners")  # a Keycloak group with the name the sync wants
    with pytest.raises(SyncError, match="another source"):
        run(acme_labs())


def test_a_document_slug_held_by_another_source_is_refused(db: Conn, run: Run) -> None:
    make_doc(db, "gh-acme-labs-security-audits-readme")
    with pytest.raises(SyncError, match="another source"):
        run(acme_labs())


def test_keycloak_groups_and_seeded_documents_are_left_alone(
    db: Conn, people: dict[str, UUID], run: Run
) -> None:
    staff = make_group(db, "staff")
    add_member(db, staff, people["bob"])
    grant(db, make_doc(db, "handbook"), staff)
    run(acme_labs())
    run(edit(acme_labs(), repos=[], teams=[]))
    assert "handbook" in seen_by(db, people["bob"])


def test_linking_an_unknown_user_is_refused(db: Conn, people: dict[str, UUID]) -> None:
    with pytest.raises(SyncError, match="no such users"):
        link_accounts(db, {"someone": "not-a-user"})


def test_a_failed_sync_changes_nothing(db: Conn, people: dict[str, UUID], run: Run) -> None:
    run(acme_labs())
    before = gh_seen(db, people["chen"])
    make_doc(db, "gh-acme-labs-security-audits-issue-9")  # not ours: the next sync must refuse
    repos = [*acme_labs().model_dump()["repos"]]
    repos[0] = {**repos[0], "issues": []}
    audits = next(r for r in repos if r["name"] == "security-audits")
    audits["issues"] = [{"number": 9, "title": "Clash"}]
    with pytest.raises((SyncError, psycopg.Error)):
        run(edit(acme_labs(), repos=repos))
    assert gh_seen(db, people["chen"]) == before


def test_the_sync_command_reports_and_a_dry_run_writes_nothing(acme: Conn, ntk: Run3) -> None:
    code, out, _ = ntk("github", "sync", "--dry-run")
    assert code == 0, out
    assert "7 GitHub accounts linked. Would change:" in out and "docs added 12" in out
    assert acme.execute("SELECT count(*) FROM github_account").fetchone() == (0,)
    assert acme.execute("SELECT count(*) FROM document WHERE slug LIKE 'gh-%%'").fetchone() == (0,)


def test_the_api_needs_a_token(ntk: Run3, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "")
    code, out, _ = ntk("github", "sync", "--api", "--dry-run")
    assert code == 1 and "GITHUB_TOKEN" in out
