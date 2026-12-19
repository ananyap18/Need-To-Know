"""Explanations for admins on the app role: the path the API takes for "Why can X see Y?".

`ntk.acl.resolver.explain` needs the admin connection; the API never has one (D-031). Here the
database function `ntk_explain` (migration 0013) does the lookup, and only for an identity in
the group `search-admins`, checked by the database with the groups on the caller's fresh token.
It also writes the audit event. The result is the same `Decision` the resolver gives.
"""

from collections.abc import Sequence
from typing import Any, NamedTuple
from uuid import UUID

import psycopg

from ntk.acl.identity import as_user
from ntk.acl.resolver import (
    Decision,
    Principal,
    UnknownDocument,
    UnknownUser,
    by_name,
    decide,
)

ADMIN_GROUP = "search-admins"
NOT_ADMIN = "NTK01"  # the SQLSTATE `ntk_explain` raises for anyone outside ADMIN_GROUP


class NotAdmin(PermissionError):
    """The caller is not (or no longer) in `search-admins`. Says nothing about the arguments."""


class Explanation(NamedTuple):
    decision: Decision
    principals: dict[str, Principal]  # who the subject acts as, nearest first


def explain_for_admin(
    conn: psycopg.Connection[Any],
    admin_id: UUID,
    user: str,
    document: str,
    groups: Sequence[str] | None = None,
) -> Explanation:
    """Why `user` may or may not see `document`, asked by the admin `admin_id`.

    `groups` are the groups on the admin's fresh token (see `as_user`): removing them from
    `search-admins` in Keycloak takes effect on their next request.
    """
    try:
        with as_user(conn, admin_id, groups):
            row = conn.execute("SELECT ntk_explain(%s, %s)", (user, document)).fetchone()
    except psycopg.Error as error:
        if error.sqlstate == NOT_ADMIN:
            raise NotAdmin from None
        raise  # anything else is a fault (a grant, RLS on the owner), not a refusal
    found = row[0] if row else {}
    if found.get("principals") is None:
        raise UnknownUser(user)
    if found.get("access_list") is None:
        raise UnknownDocument(document)
    principals = by_name(
        Principal(id=UUID(p["id"]), name=p["name"], kind=p["kind"], via=tuple(p["via"]))
        for p in found["principals"]
    )
    return Explanation(decide(user, document, principals, found["access_list"]), principals)
