"""Run database work as a user, so Row-Level Security shows only what they may see."""

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg

IDENTITY_SETTING = "ntk.user_id"
GROUPS_SETTING = "ntk.groups"


@contextmanager
def as_user(
    conn: psycopg.Connection[Any], user_id: UUID, groups: Sequence[str] | None = None
) -> Iterator[None]:
    """Run the block in a transaction whose identity is `user_id`.

    `groups`, when given, narrows the user's groups to those names (the groups their fresh
    token lists): a group counts only if the database and this list both have it. It can only
    remove access. `None` means no narrowing; an empty list means no groups at all.

    The identity is transaction-local (`set_config(..., true)`, the parameterized form of
    `SET LOCAL`), so a pooled connection never carries one user's identity into the next
    request. If the block fails, rolling back the transaction clears it too.
    """
    with conn.transaction():
        conn.execute("SELECT set_config(%s, %s, true)", (IDENTITY_SETTING, str(user_id)))
        narrowed = "" if groups is None else json.dumps(sorted(set(groups)))
        conn.execute("SELECT set_config(%s, %s, true)", (GROUPS_SETTING, narrowed))
        yield
        # Inside an outer transaction this block is only a savepoint, and releasing a
        # savepoint keeps local settings: clear the identity explicitly.
        conn.execute("SELECT set_config(%s, '', true)", (IDENTITY_SETTING,))
        conn.execute("SELECT set_config(%s, '', true)", (GROUPS_SETTING,))
