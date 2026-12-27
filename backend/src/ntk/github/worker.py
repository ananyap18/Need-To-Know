"""The GitHub worker: syncs an org when a webhook asks, and every org on a timer (D-061).

`sync_org` reads the org first (from GitHub, or a recording), then, in one transaction,
claims the requests that arrived before that read began, applies the sync and logs the run.
A request that arrives during the read stays queued for the next round, since the read may
predate its change. If the read or the sync fails, the requests stay queued and the error is
logged as a run, so nothing is lost.

`serve` waits on `LISTEN ntk_github_sync` (the queue's trigger) and also reconciles every org
every `interval` seconds, which catches deliveries GitHub never made or the API dropped.
"""

import json
import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

import psycopg

from ntk.github.client import GitHubError
from ntk.github.rest import NotFound
from ntk.github.snapshot import Org
from ntk.github.sync import Changes, sync
from ntk.ingest.embedding import Embedder

log = logging.getLogger(__name__)
CHANNEL = "ntk_github_sync"
MAX_ERROR = 500  # characters of an error kept in the log

Read = Callable[[str], Org]  # org login -> what GitHub says now


@dataclass(frozen=True)
class Run:
    org: str
    reason: str  # "webhook" if it answered requests, else "reconcile"
    requested_at: datetime | None  # the oldest request answered
    started_at: datetime
    finished_at: datetime
    changes: Changes | None
    error: str | None = None

    @property
    def freshness(self) -> timedelta | None:
        """From the oldest webhook request to the new access being committed."""
        return self.finished_at - self.requested_at if self.requested_at else None


def _now(conn: psycopg.Connection[Any]) -> datetime:
    row = conn.execute("SELECT clock_timestamp()").fetchone()
    if row is None:
        raise RuntimeError("no time from the database")
    when: datetime = row[0]
    return when


def _record(conn: psycopg.Connection[Any], run: Run) -> Run:
    conn.execute(
        "INSERT INTO github_sync_run (org, reason, requested_at, started_at, finished_at, "
        "changes, error) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            run.org,
            run.reason,
            run.requested_at,
            run.started_at,
            run.finished_at,
            json.dumps(asdict(run.changes) if run.changes else {}),
            run.error,
        ),
    )
    return run


def _failed(conn: psycopg.Connection[Any], org: str, started: datetime, err: Exception) -> Run:
    log.warning("GitHub sync of %s failed: %s", org, type(err).__name__)
    error = f"{type(err).__name__}: {err}"[:MAX_ERROR]
    return _record(conn, Run(org, "reconcile", None, started, _now(conn), None, error))


def sync_org(conn: psycopg.Connection[Any], org: str, read: Read, embedder: Embedder) -> Run:
    """Sync one org and log the run (see the module docstring)."""
    started = _now(conn)
    try:
        snapshot = read(org)
    except (GitHubError, NotFound, ValueError, KeyError, OSError) as err:  # KeyError: a field
        return _failed(conn, org, started, err)  # GitHub left out (e.g. a token that can't see it)
    try:
        with conn.transaction():
            claimed = conn.execute(
                "DELETE FROM github_sync_request WHERE org = %s AND received_at <= %s "
                "RETURNING received_at",
                (org, started),
            ).fetchall()
            changes = sync(conn, snapshot, embedder)
            requested = min((at for (at,) in claimed), default=None)
            reason = "webhook" if claimed else "reconcile"
            return _record(conn, Run(org, reason, requested, started, _now(conn), changes))
    except ValueError as err:  # SyncError, or a snapshot the mapping refuses: one bad org must
        return _failed(conn, org, started, err)  # not stop the worker, and with it every revocation


def pending(conn: psycopg.Connection[Any], orgs: Iterable[str]) -> list[str]:
    """Orgs with queued requests; requests for orgs this worker doesn't sync are dropped."""
    wanted = sorted(orgs)
    dropped = conn.execute(
        "DELETE FROM github_sync_request WHERE NOT (org = ANY(%s))", (wanted,)
    ).rowcount
    if dropped:
        log.warning("dropped %d sync requests for orgs not configured here", dropped)
    rows = conn.execute("SELECT DISTINCT org FROM github_sync_request ORDER BY org").fetchall()
    return [org for (org,) in rows]


def serve(
    conn: psycopg.Connection[Any],
    orgs: Iterable[str],
    read: Read,
    embedder: Embedder,
    *,
    interval: float,
    once: bool = False,
    on_run: Callable[[Run], None] = lambda run: None,
    stop: Callable[[], bool] = lambda: False,
) -> None:
    """Reconcile every org, then sync on each webhook request and every `interval` seconds.
    `conn` must be in autocommit mode, so notifications arrive. `once`: one round, then stop;
    `stop` is checked at least every second."""
    wanted = sorted(orgs)
    conn.execute(f"LISTEN {CHANNEL}")
    next_reconcile = time.monotonic()
    while not stop():
        if time.monotonic() >= next_reconcile:
            for org in wanted:
                on_run(sync_org(conn, org, read, embedder))
            next_reconcile = time.monotonic() + interval
        for org in pending(conn, wanted):
            on_run(sync_org(conn, org, read, embedder))
        if once:
            return
        wait = min(1.0, max(0.0, next_reconcile - time.monotonic()))
        for _ in conn.notifies(timeout=wait, stop_after=1):
            pass
