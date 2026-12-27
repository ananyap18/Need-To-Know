"""Write a GitHub org's access into the database as a diff (D-059).

`sync(conn, org, embedder)` makes the database match a snapshot: it adds and removes the org's
groups, memberships, documents and access entries, re-embeds only the documents whose text
changed, and returns what it changed. Running it twice changes nothing the second time. It runs
as the admin connection in one transaction, so a reader sees the old access or the new, never
half of each; an advisory lock keeps two syncs from interleaving.

What belongs to an org is recorded, not guessed from names: its groups carry
`app_group.source_org`, and its documents' `source_uri` starts with `https://github.com/<org>/`.
A name or slug that some other source already holds is refused, never taken over. `gh-public`
is shared by every org and holds every current member of staff (re-run the sync after adding
people).

Logins become users through `github_account` (`link_accounts`); unlinked logins are skipped,
so GitHub people with no account here get nothing. Only current staff (users in at least one
Keycloak group) get anything: someone who left keeps nothing from GitHub, even if GitHub still
lists them or their link was never removed (D-062).
"""

import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from ntk.github.mapping import PUBLIC, Doc, Group, map_org
from ntk.github.snapshot import Org
from ntk.ingest.embedding import Embedder
from ntk.ingest.store import chunk_documents

LOCK = "ntk-github-sync"

# Current staff: users in at least one Keycloak group. Someone in none has left (or was never
# set up), and gets nothing from GitHub either, public repositories included (D-062).
CURRENT_STAFF_SQL = """
SELECT u.principal_id FROM app_user u
WHERE EXISTS (
    SELECT 1 FROM group_member gm JOIN app_group g ON g.principal_id = gm.group_id
    WHERE gm.member_id = u.principal_id AND g.source = 'keycloak'
)
"""


class SyncError(ValueError):
    """The snapshot clashes with what is already in the database."""


@dataclass
class Changes:
    groups_added: int = 0
    groups_removed: int = 0
    members_added: int = 0
    members_removed: int = 0
    docs_added: int = 0
    docs_changed: int = 0
    docs_removed: int = 0
    access_added: int = 0
    access_removed: int = 0
    chunks: int = 0  # chunks written for added and changed documents

    def total(self) -> int:
        return sum(getattr(self, f.name) for f in fields(self) if f.name != "chunks")


def _link_prefix(org: Org) -> str:
    return f"https://github.com/{org.login}/".lower()


def load_accounts(path: Path) -> dict[str, str]:
    """GitHub login -> username, from a file like `data/github/accounts.toml`."""
    raw = tomllib.loads(path.read_text()).get("accounts", {})
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
        raise SyncError(f"{path}: [accounts] maps logins to usernames")
    return dict(raw)


def link_accounts(conn: psycopg.Connection[Any], links: Mapping[str, str]) -> int:
    """Make `github_account` exactly `links` (GitHub login -> username); returns the count.

    Every username must exist. A login left out loses its link, and the next sync takes away
    what it gave.
    """
    wanted = {login.lower(): user for login, user in links.items()}
    rows = conn.execute(
        "SELECT p.name, p.id FROM principal p JOIN app_user u ON u.principal_id = p.id "
        "WHERE p.name = ANY(%s)",
        (sorted(set(wanted.values())),),
    ).fetchall()
    ids: dict[str, UUID] = {name: id_ for name, id_ in rows}
    if unknown := sorted(set(wanted.values()) - set(ids)):
        raise SyncError(f"no such users: {unknown}")
    conn.execute("DELETE FROM github_account")
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO github_account (login, user_id) VALUES (%s, %s)",
            [(login, ids[user]) for login, user in sorted(wanted.items())],
        )
    return len(wanted)


def _diff(
    conn: psycopg.Connection[Any],
    table: str,
    key: str,
    value: str,
    wanted: Mapping[UUID, set[UUID]],
) -> tuple[int, int]:
    """Make the rows (key, value) of `table` for the keys in `wanted` exactly those wanted."""
    t, k_, v_ = sql.Identifier(table), sql.Identifier(key), sql.Identifier(value)
    current: dict[UUID, set[UUID]] = {k: set() for k in wanted}
    select = sql.SQL("SELECT {k}, {v} FROM {t} WHERE {k} = ANY(%s)").format(k=k_, v=v_, t=t)
    for k, v in conn.execute(select, (list(wanted),)).fetchall():
        current[k].add(v)
    add = [(k, v) for k, vs in wanted.items() for v in sorted(vs - current[k])]
    drop = [(k, v) for k, vs in current.items() for v in sorted(vs - wanted[k])]
    insert = sql.SQL("INSERT INTO {t} ({k}, {v}) VALUES (%s, %s)").format(t=t, k=k_, v=v_)
    delete = sql.SQL("DELETE FROM {t} WHERE {k} = %s AND {v} = %s").format(t=t, k=k_, v=v_)
    with conn.cursor() as cur:
        cur.executemany(insert, add)
        cur.executemany(delete, drop)
    return len(add), len(drop)


def _groups(
    conn: psycopg.Connection[Any], org: Org, wanted: Iterable[Group], changes: Changes
) -> dict[str, UUID]:
    """Create and remove the org's groups; returns name -> id for gh-public and the org's."""
    owner = org.login.lower()
    want: dict[str, tuple[str, str | None]] = {g.name: (g.display_name, owner) for g in wanted}
    want[PUBLIC] = ("Everyone (public GitHub repositories)", None)
    rows = conn.execute(
        "SELECT p.name, p.id, g.source, g.source_org, g.display_name FROM principal p "
        "JOIN app_group g ON g.principal_id = p.id "
        "WHERE p.name = ANY(%s) OR (g.source = 'github' AND g.source_org = %s)",
        (sorted(want), owner),
    ).fetchall()
    ids: dict[str, UUID] = {}
    for name, id_, source, source_org, display in rows:
        if name not in want:  # the org no longer has it
            conn.execute("DELETE FROM principal WHERE id = %s", (id_,))
            changes.groups_removed += 1
            continue
        if source != "github" or source_org != want[name][1]:
            raise SyncError(f"group {name} already belongs to another source")
        if display != want[name][0]:
            conn.execute(
                "UPDATE app_group SET display_name = %s WHERE principal_id = %s",
                (want[name][0], id_),
            )
        ids[name] = id_
    taken = conn.execute(
        "SELECT name FROM principal WHERE kind = 'user' AND name = ANY(%s)", (sorted(want),)
    ).fetchall()
    if taken:
        raise SyncError(f"names already used by users: {sorted(n for (n,) in taken)}")
    for name in sorted(set(want) - set(ids)):
        row = conn.execute(
            "INSERT INTO principal (kind, name) VALUES ('group', %s) RETURNING id", (name,)
        ).fetchone()
        if row is None:
            raise RuntimeError(f"no id returned for group {name!r}")
        conn.execute(
            "INSERT INTO app_group (principal_id, display_name, source, source_org) "
            "VALUES (%s, %s, 'github', %s)",
            (row[0], *want[name]),
        )
        ids[name] = row[0]
        changes.groups_added += 1
    return ids


def _docs(
    conn: psycopg.Connection[Any], org: Org, wanted: Iterable[Doc], changes: Changes
) -> tuple[dict[str, UUID], list[UUID]]:
    """Add, update and remove the org's documents; returns slug -> id and the ids to re-embed."""
    want = {d.slug: d for d in wanted}
    prefix = _link_prefix(org)
    rows = conn.execute(
        "SELECT slug, id, kind, title, body, source_uri FROM document "
        "WHERE slug = ANY(%s) OR left(lower(source_uri), %s) = %s",
        (sorted(want), len(prefix), prefix),
    ).fetchall()
    ids: dict[str, UUID] = {}
    stale: list[UUID] = []
    for slug, id_, kind, title, body, uri in rows:
        ours = (uri or "").lower().startswith(prefix)
        if slug not in want:
            conn.execute("DELETE FROM document WHERE id = %s", (id_,))
            changes.docs_removed += 1
            continue
        if not ours:
            raise SyncError(f"document {slug} already belongs to another source")
        d = want[slug]
        if (kind, title, body, uri) != (d.kind, d.title, d.body, d.source_uri):
            conn.execute(
                "UPDATE document SET kind = %s, title = %s, body = %s, source_uri = %s, "
                "updated_at = now() WHERE id = %s",
                (d.kind, d.title, d.body, d.source_uri, id_),
            )
            stale.append(id_)
            changes.docs_changed += 1
        ids[slug] = id_
    for slug in sorted(set(want) - set(ids)):
        d = want[slug]
        row = conn.execute(
            "INSERT INTO document (slug, kind, title, body, source_uri) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (d.slug, d.kind, d.title, d.body, d.source_uri),
        ).fetchone()
        if row is None:
            raise RuntimeError(f"no id returned for document {slug!r}")
        ids[slug] = row[0]
        stale.append(row[0])
        changes.docs_added += 1
    return ids, stale


def sync(conn: psycopg.Connection[Any], org: Org, embedder: Embedder) -> Changes:
    """Make the database's copy of `org` match the snapshot (see the module docstring)."""
    mapped = map_org(org)
    changes = Changes()
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (LOCK,))
        current = {u for (u,) in conn.execute(CURRENT_STAFF_SQL).fetchall()}
        accounts: dict[str, UUID] = {
            login: user
            for login, user in conn.execute("SELECT login, user_id FROM github_account")
            if user in current
        }

        def users(logins: Iterable[str]) -> set[UUID]:
            return {accounts[login] for login in logins if login in accounts}

        groups = _groups(conn, org, mapped.groups, changes)
        members = {groups[PUBLIC]: current}
        for g in mapped.groups:
            members[groups[g.name]] = users(g.users) | {groups[c] for c in g.groups}
        changes.members_added, changes.members_removed = _diff(
            conn, "group_member", "group_id", "member_id", members
        )

        docs, stale = _docs(conn, org, mapped.docs, changes)
        access = {docs[d.slug]: users(d.users) | {groups[n] for n in d.groups} for d in mapped.docs}
        changes.access_added, changes.access_removed = _diff(
            conn, "document_access", "document_id", "principal_id", access
        )
        if stale:
            changes.chunks = chunk_documents(conn, embedder, only=stale)
    return changes


def sync_recorded(conn: psycopg.Connection[Any], embedder: Embedder) -> Changes:
    """Link the recorded accounts and sync the recorded org: what `ntk seed` adds (D-062)."""
    from ntk.github.rest import recorded_dir, recorded_org

    with conn.transaction():
        link_accounts(conn, load_accounts(recorded_dir() / "accounts.toml"))
        return sync(conn, recorded_org(), embedder)
