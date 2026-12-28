"""Webhooks: only signed deliveries about configured orgs queue a sync; the worker answers the
queue by reading the org again, so a removal on GitHub reaches RLS, and is timed."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ntk.api.app import create_app
from ntk.config import Settings
from ntk.github.client import GitHubError
from ntk.github.rest import fixture, snapshot
from ntk.github.snapshot import Org
from ntk.github.webhook import MAX_BODY, configured_orgs, org_to_sync, signature, verified
from ntk.github.worker import Run, pending, serve, sync_org
from tests.builders import Conn
from tests.github.access import DATA, EMBEDDER, acme_labs, edit, gh_seen
from tests.roles import app_role

SECRET = "webhook-test-secret"  # noqa: S105
ORGS = frozenset({"acme-labs"})
TERRAFORM = "gh-acme-labs-infra-terraform-readme"


def test_a_signature_covers_the_exact_body() -> None:
    body = b'{"organization": {"login": "acme-labs"}}'
    assert verified(SECRET, body, signature(SECRET, body))
    assert not verified(SECRET, body + b" ", signature(SECRET, body))
    assert not verified(SECRET, body, signature("another-secret", body))
    assert not verified(SECRET, body, None)
    assert not verified("", body, signature("", body))  # no secret: nothing is trusted


@pytest.mark.parametrize(
    ("event", "payload", "org"),
    [
        ("membership", {"organization": {"login": "Acme-Labs"}}, "acme-labs"),
        ("team_add", {"organization": {"login": "acme-labs"}}, "acme-labs"),
        ("ping", {"organization": {"login": "acme-labs"}}, None),  # changes nothing
        ("star", {"organization": {"login": "acme-labs"}}, None),
        ("membership", {"organization": {"login": "someone-else"}}, None),
        ("membership", {"organization": "acme-labs"}, None),
        ("membership", ["acme-labs"], None),
    ],
)
def test_only_relevant_events_about_our_orgs_ask_for_a_sync(
    event: str, payload: Any, org: str | None
) -> None:
    assert org_to_sync(event, payload, ORGS) == org


def test_orgs_come_from_a_comma_separated_setting() -> None:
    assert configured_orgs(" Acme-Labs, ,other ") == {"acme-labs", "other"}


@pytest.fixture
def api(db: Conn) -> Iterator[TestClient]:
    @contextmanager
    def connection() -> Iterator[Conn]:
        with app_role(db):  # as the API's login would: acting as ntk_app
            yield db

    settings = Settings(github_webhook_secret=SecretStr(SECRET), github_orgs="acme-labs")
    with TestClient(create_app(settings, connection=connection)) as client:
        yield client


def deliver(api: TestClient, event: str, payload: Any, sign: str | None = SECRET) -> int:
    body = json.dumps(payload).encode()
    headers = {"X-GitHub-Event": event, "X-GitHub-Delivery": "d3c0-1"}
    if sign is not None:
        headers["X-Hub-Signature-256"] = signature(sign, body)
    return api.post("/github/webhook", content=body, headers=headers).status_code


def queued(db: Conn) -> list[tuple[str, str]]:
    return db.execute("SELECT org, event FROM github_sync_request ORDER BY received_at").fetchall()


MEMBERSHIP = {"action": "removed", "organization": {"login": "acme-labs"}}


def test_a_signed_delivery_queues_a_sync(api: TestClient, db: Conn) -> None:
    assert deliver(api, "membership", MEMBERSHIP) == 202
    assert queued(db) == [("acme-labs", "membership")]


@pytest.mark.parametrize("sign", [None, "wrong-secret"])
def test_an_unsigned_or_forged_delivery_is_refused(
    api: TestClient, db: Conn, sign: str | None
) -> None:
    assert deliver(api, "membership", MEMBERSHIP, sign=sign) == 401
    assert queued(db) == []


@pytest.mark.parametrize(
    ("event", "payload"),
    [("ping", {"zen": "Keep it simple."}), ("membership", {"organization": {"login": "x"}})],
)
def test_pings_and_other_orgs_queue_nothing(
    api: TestClient, db: Conn, event: str, payload: Any
) -> None:
    assert deliver(api, event, payload) == 204
    assert queued(db) == []


def test_an_oversized_delivery_is_refused_before_checking_it(api: TestClient, db: Conn) -> None:
    body = b"x" * (MAX_BODY + 1)
    headers = {"X-GitHub-Event": "push", "X-Hub-Signature-256": signature(SECRET, body)}
    assert api.post("/github/webhook", content=body, headers=headers).status_code == 413
    assert queued(db) == []


def test_without_a_secret_there_is_no_webhook() -> None:
    with TestClient(create_app(Settings(github_webhook_secret=SecretStr("")))) as client:
        body = json.dumps(MEMBERSHIP).encode()
        headers = {"X-GitHub-Event": "membership", "X-Hub-Signature-256": signature("", body)}
        assert client.post("/github/webhook", content=body, headers=headers).status_code == 404


def test_the_app_role_can_only_add_requests(db: Conn) -> None:
    db.execute("INSERT INTO github_sync_request (org, event) VALUES ('acme-labs', 'team')")
    for query in [
        "SELECT org FROM github_sync_request",
        "DELETE FROM github_sync_request",
        "UPDATE github_sync_request SET org = 'x'",
        "SELECT org FROM github_sync_run",
    ]:
        with (
            app_role(db),
            pytest.raises(psycopg.errors.InsufficientPrivilege),
            db.transaction(),
        ):
            db.execute(query)
    assert len(queued(db)) == 1


def without_chen(org: Org) -> Org:
    teams = [
        {**t.model_dump(), "members": [m for m in t.members if m != "chenwei"]} for t in org.teams
    ]
    return edit(org, teams=teams)


def test_a_webhook_after_a_team_removal_takes_access_away(
    api: TestClient, db: Conn, people: dict[str, UUID]
) -> None:
    sync_org(db, "acme-labs", lambda _: acme_labs(), EMBEDDER)
    assert TERRAFORM in gh_seen(db, people["chen"])
    github_now = without_chen(acme_labs())  # chen leaves the infra team on GitHub...
    assert deliver(api, "membership", MEMBERSHIP) == 202  # ...and GitHub tells us
    runs: list[Run] = []
    serve(db, ORGS, lambda _: github_now, EMBEDDER, interval=3600, once=True, on_run=runs.append)
    assert TERRAFORM not in gh_seen(db, people["chen"])
    webhook = [r for r in runs if r.reason == "webhook"]
    assert len(webhook) == 1 and webhook[0].freshness is not None
    assert queued(db) == []
    logged = db.execute("SELECT reason, requested_at IS NOT NULL FROM github_sync_run").fetchall()
    assert ("webhook", True) in logged


def test_a_request_arriving_during_the_read_waits_for_the_next_round(
    db: Conn, people: dict[str, UUID]
) -> None:
    def read(login: str) -> Org:
        db.execute("INSERT INTO github_sync_request (org, event) VALUES ('acme-labs', 'team')")
        return acme_labs()

    run = sync_org(db, "acme-labs", read, EMBEDDER)
    assert run.reason == "reconcile"  # the request came after the read began
    assert pending(db, ORGS) == ["acme-labs"]


def unreachable(login: str) -> Org:
    raise GitHubError("GitHub answered 503 for /orgs/acme-labs")


def without_base_permission(login: str) -> Org:
    """GitHub leaves the base permission out for a token that can't administer the org."""
    get = fixture(DATA / "acme-labs.json")

    def trimmed(path: str) -> Any:
        found = get(path)
        if isinstance(found, dict):
            return {k: v for k, v in found.items() if k != "default_repository_permission"}
        return found

    return snapshot(login, trimmed)


def colliding_teams(login: str) -> Org:
    org = acme_labs()
    twin = {**org.teams[0].model_dump(), "slug": org.teams[0].slug.replace("-", "_") + "_"}
    return edit(org, teams=[*(t.model_dump() for t in org.teams), twin])


@pytest.mark.parametrize(
    ("read", "error"),
    [
        (unreachable, "503"),
        (without_base_permission, "default_repository_permission"),
        (colliding_teams, "collide"),  # refused by the mapping, inside the sync
    ],
)
def test_a_failed_sync_keeps_the_requests_and_logs_the_error(
    db: Conn, people: dict[str, UUID], read: Callable[[str], Org], error: str
) -> None:
    db.execute("INSERT INTO github_sync_request (org, event) VALUES ('acme-labs', 'team')")
    run = sync_org(db, "acme-labs", read, EMBEDDER)
    assert run.error and error in run.error and run.changes is None
    assert pending(db, ORGS) == ["acme-labs"]
    assert db.execute("SELECT error IS NOT NULL FROM github_sync_run").fetchall() == [(True,)]


def test_requests_for_orgs_this_worker_doesnt_sync_are_dropped(db: Conn) -> None:
    db.execute("INSERT INTO github_sync_request (org, event) VALUES ('other-org', 'team')")
    assert pending(db, ORGS) == []
    assert queued(db) == []
