"""Write the seed into the database. Runs as the admin: the app role can't write these tables."""

from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from ntk.seed.org import Org

SEEDED_TABLES = (
    "audit_event",  # refers to users; reloading the seed starts a fresh log
    "chunk",
    "document_access",
    "document",
    "github_account",
    "group_member",
    "app_group",
    "app_user",
    "principal",
)


def is_empty(conn: psycopg.Connection[Any]) -> bool:
    row = conn.execute("SELECT NOT EXISTS (SELECT 1 FROM principal)").fetchone()
    return bool(row and row[0])


def clear(conn: psycopg.Connection[Any]) -> None:
    """Delete every seeded row. Only for databases holding seed data."""
    tables = sql.SQL(", ").join(sql.Identifier(t) for t in SEEDED_TABLES)
    conn.execute(sql.SQL("TRUNCATE {}").format(tables))


def write_org(conn: psycopg.Connection[Any], org: Org) -> dict[str, UUID]:
    """Insert every person and group with their memberships; returns name -> principal id."""
    ids: dict[str, UUID] = {}
    for kind, names in (("user", org.person), ("group", org.group)):
        for name in names:
            row = conn.execute(
                "INSERT INTO principal (kind, name) VALUES (%s, %s) RETURNING id", (kind, name)
            ).fetchone()
            if row is None:
                raise RuntimeError(f"no id returned for {kind} {name!r}")
            ids[name] = row[0]

    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO app_user (principal_id, email, display_name) VALUES (%s, %s, %s)",
            [(ids[p.name], org.email(p.name), p.display_name) for p in org.people],
        )
        cur.executemany(
            "INSERT INTO app_group (principal_id, display_name) VALUES (%s, %s)",
            [(ids[g.name], g.display_name) for g in org.group.values()],
        )
        cur.executemany(
            "INSERT INTO group_member (group_id, member_id) VALUES (%s, %s)",
            [
                (ids[group], ids[member])
                for group, members in org.direct_members.items()
                for member in members
            ],
        )
    return ids
