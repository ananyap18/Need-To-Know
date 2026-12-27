"""Test data builders: one place to create rows, so tests don't repeat INSERTs.

Each builder takes a connection and returns the new row's id. Defaults are filled in from the
name, so tests only spell out what they care about.
"""

from typing import Any, Literal
from uuid import UUID

import psycopg
from psycopg.rows import TupleRow

Conn = psycopg.Connection[TupleRow]


def _one_id(conn: Conn, query: str, params: tuple[object, ...]) -> UUID:
    row = conn.execute(query, params).fetchone()
    assert row is not None
    value = row[0]
    assert isinstance(value, UUID)
    return value


def make_principal(conn: Conn, kind: Literal["user", "group"], name: str) -> UUID:
    return _one_id(
        conn, "INSERT INTO principal (kind, name) VALUES (%s, %s) RETURNING id", (kind, name)
    )


def make_user(conn: Conn, name: str, *, display_name: str | None = None) -> UUID:
    user_id = make_principal(conn, "user", name)
    conn.execute(
        "INSERT INTO app_user (principal_id, email, display_name) VALUES (%s, %s, %s)",
        (user_id, f"{name}@acme.test", display_name or name.title()),
    )
    return user_id


def make_group(
    conn: Conn,
    name: str,
    *,
    display_name: str | None = None,
    source: Literal["keycloak", "github"] = "keycloak",
) -> UUID:
    group_id = make_principal(conn, "group", name)
    conn.execute(
        "INSERT INTO app_group (principal_id, display_name, source) VALUES (%s, %s, %s)",
        (group_id, display_name or name.replace("-", " ").title(), source),
    )
    return group_id


def add_member(conn: Conn, group_id: UUID, member_id: UUID) -> None:
    conn.execute(
        "INSERT INTO group_member (group_id, member_id) VALUES (%s, %s)", (group_id, member_id)
    )


def make_doc(
    conn: Conn,
    slug: str,
    *,
    kind: Literal["doc", "ticket", "code"] = "doc",
    title: str | None = None,
    body: str = "",
    source_uri: str | None = None,
) -> UUID:
    return _one_id(
        conn,
        "INSERT INTO document (slug, kind, title, body, source_uri) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (slug, kind, title or slug.replace("-", " ").capitalize(), body, source_uri),
    )


def grant(conn: Conn, document_id: UUID, principal_id: UUID) -> None:
    conn.execute(
        "INSERT INTO document_access (document_id, principal_id) VALUES (%s, %s)",
        (document_id, principal_id),
    )


def org_data() -> dict[str, Any]:
    """A tiny valid org file, as parsed TOML: tests change one thing and expect a complaint."""
    return {
        "company": {"name": "Tiny", "email_domain": "tiny.test"},
        "groups": [
            {"name": "everyone", "display_name": "Everyone", "subgroups": ["team"]},
            {"name": "team", "display_name": "Team"},
        ],
        "people": [
            {"name": "boss", "display_name": "Boss", "title": "CEO", "groups": ["everyone"]},
            {
                "name": "worker",
                "display_name": "Worker",
                "title": "Engineer",
                "manager": "boss",
                "groups": ["team"],
            },
        ],
    }
