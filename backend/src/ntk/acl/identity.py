"""Run database work as a user, so Row-Level Security shows only what they may see."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import psycopg

IDENTITY_SETTING = "ntk.user_id"


@contextmanager
def as_user(conn: psycopg.Connection[Any], user_id: UUID) -> Iterator[None]:
    """Run the block in a transaction whose identity is `user_id`.

    The identity is transaction-local (`set_config(..., true)`, the parameterized form of
    `SET LOCAL`), so a pooled connection never carries one user's identity into the next
    request. If the block fails, rolling back the transaction clears it too.
    """
    with conn.transaction():
        conn.execute("SELECT set_config(%s, %s, true)", (IDENTITY_SETTING, str(user_id)))
        yield
        # Inside an outer transaction this block is only a savepoint, and releasing a
        # savepoint keeps local settings: clear the identity explicitly.
        conn.execute("SELECT set_config(%s, '', true)", (IDENTITY_SETTING,))
