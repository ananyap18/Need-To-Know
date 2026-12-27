"""Shared checks for the GitHub tests."""

from uuid import UUID

from ntk.github.rest import fixture, snapshot
from ntk.github.snapshot import Org
from ntk.github.sync import load_accounts
from ntk.ingest.embedding import make_embedder
from ntk.seed.org import REPO_ROOT
from tests.builders import Conn
from tests.roles import seen_by

DATA = REPO_ROOT / "data" / "github"
ACCOUNTS = load_accounts(DATA / "accounts.toml")
EMBEDDER = make_embedder("fake")


def acme_labs() -> Org:
    return snapshot("acme-labs", fixture(DATA / "acme-labs.json"))


def edit(org: Org, **changes: object) -> Org:
    return Org.model_validate({**org.model_dump(), **changes})


def gh_seen(db: Conn, user: UUID, groups: list[str] | None = None) -> set[str]:
    return {s for s in seen_by(db, user, groups=groups) if s.startswith("gh-")}
