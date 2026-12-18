"""Shared fixtures. Add fixtures here instead of repeating setup in test files.

Database tests need Postgres running: locally `docker compose up -d db` (settings come from the
repo's .env); in CI a service container. They use a throwaway database, never the real one.
"""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql

from ntk.api.app import create_app
from ntk.config import get_settings
from tests.builders import Conn

BACKEND = Path(__file__).resolve().parents[1]
TEST_DB = "ntk_test"


@pytest.fixture
def client() -> Iterator[TestClient]:
    """An HTTP client for a fresh app instance (no network, no server process)."""
    with TestClient(create_app()) as test_client:
        yield test_client


def recreate_database(name: str) -> None:
    with psycopg.connect(get_settings().admin_conninfo(), autocommit=True) as conn:
        drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        conn.execute(drop)
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def drop_database(name: str) -> None:
    with psycopg.connect(get_settings().admin_conninfo(), autocommit=True) as conn:
        drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        conn.execute(drop)


def migrate(dbname: str, revision: str = "head", *, down: bool = False) -> None:
    """Run the Alembic migrations against the database `dbname`."""
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["url"] = get_settings().admin_url(dbname)
    if down:
        command.downgrade(config, revision)
    else:
        command.upgrade(config, revision)


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    """A fresh database with every migration applied, shared by the whole test run."""
    recreate_database(TEST_DB)
    migrate(TEST_DB)
    yield TEST_DB
    drop_database(TEST_DB)


@pytest.fixture
def db(migrated_db: str) -> Iterator[Conn]:
    """A connection whose changes are always rolled back, so tests never see each other's data.

    Inside a test, `with db.transaction():` is a savepoint: use it around statements that are
    expected to fail, so the rest of the test can keep using the connection.
    """
    conninfo = get_settings().admin_conninfo(migrated_db)
    with (
        psycopg.connect(conninfo, autocommit=True) as conn,
        conn.transaction(force_rollback=True),
    ):
        yield conn
