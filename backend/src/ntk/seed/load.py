"""Write the seed into the database. Runs as the admin: the app role can't write these tables."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

import psycopg
from psycopg import sql

from ntk.seed.org import Org

if TYPE_CHECKING:
    from ntk.seed.items import Manifest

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


class SeedMismatch(Exception):
    """The database's people and groups differ from the org file: reload the seed instead."""


def principal_ids(conn: psycopg.Connection[Any], org: Org) -> dict[str, UUID]:
    """name -> id for the org's people and groups already in the database."""
    ids: dict[str, UUID] = {}
    for kind, names in (("user", list(org.person)), ("group", list(org.group))):
        rows = conn.execute(
            "SELECT name, id FROM principal WHERE kind = %s AND name = ANY(%s)", (kind, names)
        ).fetchall()
        ids.update({name: pid for name, pid in rows})
    return ids


def add_new_items(conn: psycopg.Connection[Any], manifest: "Manifest", org: Org) -> dict[str, UUID]:
    """Insert the manifest's items the database doesn't have yet; returns slug -> document id.

    For a database already seeded, such as the hosted one, where a full reload would also wipe
    the audit log and the synced GitHub data. Existing items, people and groups are left as
    they are: an item whose text or access changed needs a full reload.
    """
    from ntk.seed.items import write_items

    have = {r[0] for r in conn.execute("SELECT slug FROM document").fetchall()}
    new = [item for item in manifest.items if item.slug not in have]
    ids = principal_ids(conn, org)
    missing = sorted({name for item in new for name in item.access} - set(ids))
    if missing:
        raise SeedMismatch(f"not in the database: {', '.join(missing)}")
    return write_items(conn, manifest, ids, only={item.slug for item in new})
