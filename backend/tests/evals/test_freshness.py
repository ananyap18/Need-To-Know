"""Freshness, end to end: a GitHub team removal reaches Row-Level Security within the goal."""

from collections.abc import Iterator

import psycopg
import pytest

from ntk.config import get_settings
from ntk.evals.freshness import GOAL, format_markdown, measure, plan_for, remove, summary
from ntk.github.mapping import map_org, readable
from tests.builders import add_member, make_group, make_user
from tests.conftest import drop_database, migrate, recreate_database, throwaway_db
from tests.github.access import ACCOUNTS, EMBEDDER, acme_labs

FRESH_DB = throwaway_db("ntk_test_freshness")


@pytest.fixture(scope="module")
def committed() -> Iterator[str]:
    """A database of its own: the worker's connection must see committed rows."""
    recreate_database(FRESH_DB)
    migrate(FRESH_DB)
    conninfo = get_settings().admin_conninfo(FRESH_DB)
    with psycopg.connect(conninfo, autocommit=True) as conn:
        staff = make_group(conn, "staff")  # current staff: in a Keycloak group
        for user in ACCOUNTS.values():
            add_member(conn, staff, make_user(conn, user))
    yield conninfo
    drop_database(FRESH_DB)


def test_the_plan_picks_a_document_only_the_team_gives() -> None:
    org = acme_labs()
    plan = plan_for(org, ACCOUNTS)
    login = plan.login
    assert plan.probe in readable(map_org(org), login)
    assert plan.probe not in readable(map_org(remove(org, plan.team, login)), login)


def test_a_removal_on_github_is_enforced_within_the_goal(committed: str) -> None:
    plan, trials = measure(committed, acme_labs(), ACCOUNTS, EMBEDDER, trials=2)
    assert [t.change for t in trials] == ["remove", "grant"] * 2
    s = summary(trials)
    assert s["remove"]["max"] < GOAL and s["grant"]["max"] < GOAL
    assert all(t.worker_seconds is not None for t in trials)  # the worker logged each one
    assert "meets the 60 s goal" in format_markdown(plan, trials, interval=600)
