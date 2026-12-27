"""Freshness: how long a change on GitHub takes to reach Row-Level Security (goal: under 60 s).

Each trial removes someone from a team on "GitHub" (the recorded org, changed in memory),
sends the signed webhook GitHub would send to the real API (served by uvicorn on a local
port, over HTTP), and times
until that person's query, as the app role under RLS, no longer returns a document only the
team gave them. Then it restores them and times the grant the same way. The real worker
(`ntk.github.worker.serve`, LISTEN included) runs in a thread on its own connection.

Not measured: GitHub's own delay before delivering a webhook (usually a second or two) and
reading a real org over the API (`--api` timings scale with its size). The worker's
reconciliation interval bounds a lost delivery; it is reported, not exercised.

The database must hold the users the accounts file links (the Acme seed); the run leaves the
org synced as recorded. Reports go to `evals/runs/` (git-ignored).
"""

import json
import secrets
import statistics
import threading
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import uvicorn
from pydantic import SecretStr

from ntk.acl.identity import as_user
from ntk.api.app import create_app
from ntk.config import Settings
from ntk.evals.retrieval import RUNS_DIR
from ntk.github.mapping import map_org, readable
from ntk.github.snapshot import Org
from ntk.github.sync import link_accounts, sync
from ntk.github.webhook import signature
from ntk.github.worker import Run, serve
from ntk.ingest.embedding import Embedder

GOAL = 60.0  # seconds
POLL = 0.02  # seconds between checks


@dataclass(frozen=True)
class Trial:
    change: str  # "remove" or "grant"
    seconds: float  # webhook sent -> RLS agrees
    worker_seconds: float | None  # the worker's own log: request queued -> sync committed


@dataclass(frozen=True)
class Plan:
    login: str
    user: str
    team: str
    probe: str  # a document only the team gives them


def plan_for(org: Org, accounts: dict[str, str]) -> Plan:
    """A linked login whose team gives them a document nothing else does."""
    mapped = map_org(org)
    for team in sorted(org.teams, key=lambda t: t.slug):
        for login in sorted(team.members):
            if login.lower() not in accounts:
                continue
            without = remove(org, team.slug, login)
            lost = readable(mapped, login) - readable(map_org(without), login)
            if lost:
                return Plan(login, accounts[login.lower()], team.slug, sorted(lost)[0])
    raise ValueError("no linked team member loses a document by leaving their team")


def remove(org: Org, team: str, login: str) -> Org:
    teams = [
        {**t.model_dump(), "members": [m for m in t.members if t.slug != team or m != login]}
        for t in org.teams
    ]
    return Org.model_validate({**org.model_dump(), "teams": teams})


@contextmanager
def _worker(
    conninfo: str, org: str, state: dict[str, Org], embedder: Embedder
) -> Iterator[list[Run]]:
    runs: list[Run] = []
    done = threading.Event()

    def work() -> None:
        with psycopg.connect(conninfo, autocommit=True) as conn:
            serve(
                conn,
                [org],
                lambda _login: state["org"],
                embedder,
                interval=3600,
                on_run=runs.append,
                stop=done.is_set,
            )

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    try:
        yield runs
    finally:
        done.set()
        thread.join(timeout=10)


@contextmanager
def _serve_api(app: Any) -> Iterator[str]:
    """The app on 127.0.0.1 (a free port) in a thread; yields its base URL."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("the API didn't start")
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def _post(url: str, body: bytes, headers: dict[str, str]) -> int:
    if not url.startswith("http://127.0.0.1:"):
        raise ValueError("the eval only posts to its own local API")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        status: int = response.status
    return status


def measure(
    conninfo: str,
    org: Org,
    accounts: dict[str, str],
    embedder: Embedder,
    *,
    trials: int = 5,
    timeout: float = GOAL * 2,
) -> tuple[Plan, list[Trial]]:
    plan = plan_for(org, accounts)
    login = org.login.lower()
    without = remove(org, plan.team, plan.login)
    with psycopg.connect(conninfo, autocommit=True) as admin:
        with admin.transaction():
            link_accounts(admin, accounts)
            sync(admin, org, embedder)
        row = admin.execute(
            "SELECT user_id FROM github_account WHERE login = %s", (plan.login.lower(),)
        ).fetchone()
    if row is None:
        raise ValueError(f"{plan.login} isn't linked")
    user: UUID = row[0]

    @contextmanager
    def app_connection() -> Iterator[psycopg.Connection[Any]]:
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute("SET ROLE ntk_app")  # as the API's login: RLS applies
            yield conn

    secret = secrets.token_hex(16)
    settings = Settings(github_webhook_secret=SecretStr(secret), github_orgs=login)
    state = {"org": org}
    results: list[Trial] = []
    with (
        _worker(conninfo, login, state, embedder) as runs,
        _serve_api(create_app(settings, connection=app_connection)) as base,
        app_connection() as reader,
    ):

        def sees() -> bool:
            with as_user(reader, user):
                found = reader.execute(
                    "SELECT 1 FROM document WHERE slug = %s", (plan.probe,)
                ).fetchone()
            return found is not None

        for _ in range(trials):
            for change, target, visible in (("remove", without, False), ("grant", org, True)):
                before = len(runs)
                state["org"] = target  # GitHub changes...
                body = json.dumps({"action": change, "organization": {"login": login}}).encode()
                started = time.perf_counter()
                status = _post(  # ...and tells us
                    f"{base}/github/webhook",
                    body,
                    {
                        "Content-Type": "application/json",
                        "X-GitHub-Event": "membership",
                        "X-Hub-Signature-256": signature(secret, body),
                    },
                )
                if status != 202:
                    raise RuntimeError(f"the webhook answered {status}")
                while sees() != visible:
                    if time.perf_counter() - started > timeout:
                        raise TimeoutError(f"{change} not enforced within {timeout:g} s")
                    time.sleep(POLL)
                seconds = time.perf_counter() - started
                worker = [r.freshness for r in runs[before:] if r.freshness is not None]
                results.append(
                    Trial(change, seconds, worker[0].total_seconds() if worker else None)
                )
    state["org"] = org
    return plan, results


def summary(trials: list[Trial]) -> dict[str, dict[str, float]]:
    found: dict[str, dict[str, float]] = {}
    for change in ("remove", "grant"):
        times = sorted(t.seconds for t in trials if t.change == change)
        if times:
            found[change] = {
                "p50": statistics.median(times),
                "p95": times[min(len(times) - 1, round(0.95 * (len(times) - 1)))],
                "max": times[-1],
            }
    return found


def format_markdown(plan: Plan, trials: list[Trial], interval: float) -> str:
    s = summary(trials)
    worst = s.get("remove", {}).get("max", float("inf"))
    verdict = "meets" if worst < GOAL else "misses"
    lines = [
        "# Freshness: GitHub change to enforcement",
        "",
        f"{plan.user} ({plan.login}) leaves and rejoins team `{plan.team}`; the probe is "
        f"`{plan.probe}`. {len(trials) // 2} trials each way.",
        "",
        f"**Removal enforced in at most {worst:.2f} s**, which {verdict} the {GOAL:g} s goal.",
        "",
        "| Change | p50 (s) | p95 (s) | max (s) |",
        "|---|---|---|---|",
        *(
            f"| {change} | {v['p50']:.2f} | {v['p95']:.2f} | {v['max']:.2f} |"
            for change, v in s.items()
        ),
        "",
        "Measured from sending the signed webhook to the API until a query as the app role, under",
        "Row-Level Security, agrees. GitHub's delivery delay and reading a real org are not",
        f"included. A lost delivery is caught by the worker's full sync every {interval:g} s.",
        "",
    ]
    return "\n".join(lines)


def save_report(
    plan: Plan, trials: list[Trial], interval: float, runs_dir: Path = RUNS_DIR
) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"freshness-{stamp}.json"
    report = {
        "plan": asdict(plan),
        "goal_seconds": GOAL,
        "summary": summary(trials),
        "trials": [asdict(t) for t in trials],
    }
    path.write_text(json.dumps(report, indent=2) + "\n")
    path.with_suffix(".md").write_text(format_markdown(plan, trials, interval))
    return path
