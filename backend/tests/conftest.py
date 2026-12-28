"""Shared fixtures. Add fixtures here instead of repeating setup in test files.

Database tests need Postgres running: locally `docker compose up -d db` (settings come from the
repo's .env); in CI a service container. They use a throwaway database, never the real one.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from psycopg import sql

from mockhr.app import Settings as HrSettings
from mockhr.app import create_app as create_hr_app
from ntk.acl.matrix import Matrix, load_matrix
from ntk.api.app import create_app
from ntk.api.auth import group_names
from ntk.cli import main
from ntk.config import get_settings
from ntk.github.sync import sync_recorded
from ntk.ingest.embedding import make_embedder
from ntk.ingest.store import chunk_documents
from ntk.seed.items import load_manifest, write_items
from ntk.seed.load import write_org
from ntk.seed.org import load_org
from ntk.tracing import provider_with
from tests.builders import Conn

BACKEND = Path(__file__).resolve().parents[1]
KEYCLOAK_ISSUER = "http://localhost:8080/realms/acme"  # the local realm both services trust


def throwaway_db(base: str) -> str:
    """A throwaway database name unique to this checkout, so worktrees can test in parallel.

    `NTK_TEST_DB_SUFFIX` overrides the suffix (e.g. two runs in one checkout); by default it is
    a short hash of the checkout's path. Two runs sharing a name drop each other's databases.
    """
    suffix = (
        os.environ.get("NTK_TEST_DB_SUFFIX")
        or hashlib.sha256(str(BACKEND).encode()).hexdigest()[:8]
    )
    return f"{base}_{suffix}"


# Tests create and drop databases: never against the hosted one (D-066).
if os.environ.get("NTK_DB", "local") != "local":
    raise pytest.UsageError("tests run on the local database only: unset NTK_DB")

TEST_DB = throwaway_db("ntk_test")
ACME_DB = throwaway_db("ntk_test_acme")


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


@pytest.fixture(scope="session")
def matrix() -> Matrix:
    """The permission matrix: who may see each item and pay record, and why."""
    return load_matrix()


@pytest.fixture(scope="session")
def acme_db() -> Iterator[str]:
    """A second test database holding the whole Acme seed, loaded once per test run."""
    recreate_database(ACME_DB)
    migrate(ACME_DB)
    with psycopg.connect(get_settings().admin_conninfo(ACME_DB)) as conn:
        write_items(conn, load_manifest(), write_org(conn, load_org()))
        chunk_documents(conn, make_embedder("fake"))
        sync_recorded(conn, make_embedder("fake"))  # the recorded GitHub org, as `ntk seed`
    yield ACME_DB
    drop_database(ACME_DB)


@pytest.fixture
def acme(acme_db: str) -> Iterator[Conn]:
    """Like `db`, but on the seeded Acme database. Changes are rolled back after each test."""
    conninfo = get_settings().admin_conninfo(acme_db)
    with (
        psycopg.connect(conninfo, autocommit=True) as conn,
        conn.transaction(force_rollback=True),
    ):
        yield conn


Run = Callable[..., tuple[int, str, str]]


@pytest.fixture
def ntk(
    acme_db: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Iterator[Run]:
    """Run `ntk ...` against the Acme test database; returns (exit code, stdout, stderr).

    Commands commit (the audit log rows of `ntk agent` and `ntk acl explain`): the rows a test
    wrote are deleted afterwards, so other tests see the shared database as seeded.
    """
    monkeypatch.setenv("POSTGRES_DB", acme_db)
    monkeypatch.setenv("NTK_EMBEDDING_MODEL", "fake")  # tests never load a real model
    monkeypatch.setenv("NTK_RERANKER", "fake")
    get_settings.cache_clear()
    conninfo = get_settings().admin_conninfo(acme_db)
    with psycopg.connect(conninfo, autocommit=True) as conn:
        before = {r[0] for r in conn.execute("SELECT id FROM audit_event")}

    def run(*args: str) -> tuple[int, str, str]:
        code = main(list(args))
        out, err = capsys.readouterr()
        return code, out, err

    yield run
    get_settings.cache_clear()
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute("DELETE FROM audit_event WHERE NOT (id = ANY (%s))", (list(before),))


Token = Callable[..., str]

REALM_FILE = Path(__file__).parents[2] / "infra" / "keycloak" / "realms" / "acme-realm.json"


SEARCH_ADMIN = "lucia"  # the one persona in search-admins (D-041)


def token_groups(username: str) -> list[str]:
    """Group names the API reads from `username`'s fresh token (parents included)."""
    return list(group_names(realm_groups(username)))


def realm_groups(username: str) -> list[str]:
    """The group paths Keycloak's `groups` mapper puts on `username`'s tokens, from the realm."""
    users = json.loads(REALM_FILE.read_text())["users"]
    return next((u.get("groups", []) for u in users if u["username"] == username), [])


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    """Stands in for Keycloak's signing key: services under test trust only its public half."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def token(signing_key: rsa.RSAPrivateKey) -> Token:
    """Build an access token as Keycloak would; keyword arguments override or drop claims.

    `token("alice")` is valid for both NeedToKnow and the mock HR service (Keycloak's
    `needtoknow` client adds both audiences); `token("alice", aud="other")` changes a claim;
    `token("alice", exp=None)` leaves `exp` out; `groups=` replaces the group paths (by default
    the ones the Acme realm gives that user); `key=` and `algorithm=` change the signing.
    """

    def make(username: str, *, key: Any = None, algorithm: str = "RS256", **claims: Any) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": KEYCLOAK_ISSUER,
            "aud": ["needtoknow-api", "mock-hr", "account"],
            "sub": f"id-{username}",
            "typ": "Bearer",
            "preferred_username": username,
            "groups": realm_groups(username),
            "iat": now,
            "exp": now + 300,
        }
        payload.update(claims)
        payload = {k: v for k, v in payload.items() if v is not None}
        return jwt.encode(payload, key if key is not None else signing_key, algorithm=algorithm)

    return make


@pytest.fixture(scope="session")
def hr(signing_key: rsa.RSAPrivateKey) -> Iterator[TestClient]:
    """The mock HR API, trusting only `signing_key`'s public half (no network, no Keycloak)."""
    public = signing_key.public_key()
    with TestClient(create_hr_app(HrSettings(), resolve_key=lambda _token: public)) as client:
        yield client


@pytest.fixture(scope="session")
def span_exporter() -> InMemorySpanExporter:
    """Every span from this test run, in memory (the global provider can be set only once)."""
    exporter = InMemorySpanExporter()
    trace.set_tracer_provider(provider_with(SimpleSpanProcessor(exporter)))
    return exporter


@pytest.fixture
def spans(span_exporter: InMemorySpanExporter) -> Callable[[], list[ReadableSpan]]:
    """The spans finished during this test so far."""
    span_exporter.clear()
    return lambda: list(span_exporter.get_finished_spans())
