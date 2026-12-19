"""Who is a user, as far as permissions go: the user plus every group they're in, and why.

This reads the identity tables directly, so it needs the admin connection (the app role can't
read them). It is for operators and tests: `explain` reveals the access lists of documents the
user can't see, so its output must never reach that user. Row-Level Security does the real
enforcement with the same rules (`ntk_current_principals()`); tests check the two agree.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

import psycopg


class UnknownUser(LookupError):
    pass


class UnknownDocument(LookupError):
    pass


@dataclass(frozen=True)
class Principal:
    id: UUID
    name: str
    kind: Literal["user", "group"]
    via: tuple[str, ...]  # the shortest membership chain from the user, ending with this name

    @property
    def chain(self) -> str:
        return " → ".join(self.via)


# Walk upward from the user through group_member. The path array stops cycles and records why
# each group applies; DISTINCT ON keeps the shortest chain to each principal.
PRINCIPALS_SQL = """
WITH RECURSIVE reach (id, path, seen) AS (
    SELECT p.id, ARRAY[p.name], ARRAY[p.id]
    FROM principal p
    WHERE p.kind = 'user' AND p.name = %(user)s
    UNION ALL
    SELECT g.id, r.path || g.name, r.seen || g.id
    FROM reach r
    JOIN group_member gm ON gm.member_id = r.id
    JOIN principal g ON g.id = gm.group_id
    WHERE NOT g.id = ANY (r.seen)
)
SELECT DISTINCT ON (r.id) r.id, p.name, p.kind, r.path
FROM reach r JOIN principal p ON p.id = r.id
ORDER BY r.id, cardinality(r.path), r.path
"""


def principals_of(conn: psycopg.Connection[Any], user: str) -> dict[str, Principal]:
    """Every principal that `user` acts as, by name: the user and all groups, nested included."""
    rows = conn.execute(PRINCIPALS_SQL, {"user": user}).fetchall()
    if not rows:
        raise UnknownUser(user)
    return by_name(Principal(id=r[0], name=r[1], kind=r[2], via=tuple(r[3])) for r in rows)


def by_name(principals: Iterable[Principal]) -> dict[str, Principal]:
    """Principals keyed by name, nearest first (shortest chain, then name)."""
    return {p.name: p for p in sorted(principals, key=lambda p: (len(p.via), p.name))}


@dataclass(frozen=True)
class Decision:
    user: str
    document: str
    allowed: bool
    access_list: tuple[str, ...]  # who the document is shared with
    matches: tuple[Principal, ...]  # the user's principals that are on the access list

    @property
    def reason(self) -> str:
        if self.allowed:
            return "; ".join(f"{m.chain} (on the access list)" for m in self.matches)
        shared = ", ".join(self.access_list) or "nobody"
        return f"{self.user} is not on the access list ({shared}), directly or through a group"


def explain(conn: psycopg.Connection[Any], user: str, document: str) -> Decision:
    """Whether `user` may see the document with slug `document`, and why."""
    principals = principals_of(conn, user)
    row = conn.execute(
        """
        SELECT coalesce(array_agg(p.name ORDER BY p.name) FILTER (WHERE p.name IS NOT NULL), '{}')
        FROM document d
        LEFT JOIN document_access a ON a.document_id = d.id
        LEFT JOIN principal p ON p.id = a.principal_id
        WHERE d.slug = %s
        GROUP BY d.id
        """,
        (document,),
    ).fetchone()
    if row is None:
        raise UnknownDocument(document)
    return decide(user, document, principals, row[0])


def decide(
    user: str, document: str, principals: dict[str, Principal], access_list: Iterable[str]
) -> Decision:
    """The decision for a user acting as `principals` on a document shared with `access_list`."""
    shared = tuple(access_list)
    matches = tuple(principals[name] for name in shared if name in principals)
    return Decision(user, document, bool(matches), shared, matches)
