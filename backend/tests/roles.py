"""Look at the database the way the app does: as `ntk_app`, optionally as a user.

Tests build data as the admin (builders), then read it through `seen_by` / `app_role` so Row-Level
Security applies. The role switch is undone at the end, even inside the test's outer transaction.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from ntk.acl.identity import as_user
from tests.builders import Conn

APP_ROLE = "ntk_app"


@contextmanager
def app_role(conn: Conn) -> Iterator[None]:
    """Run the block as the app role, with no identity unless the block sets one."""
    conn.execute("SET ROLE ntk_app")
    try:
        yield
    finally:
        conn.execute("RESET ROLE")


def seen_by(
    conn: Conn,
    user_id: UUID | None,
    query: str = "SELECT slug FROM document",
    groups: Sequence[str] | None = None,
) -> set[str]:
    """The first column of `query`'s rows, as the app sees them for `user_id` (None: no one).

    `groups` narrows the user's groups to those names, as the groups on a fresh token do.
    """
    with app_role(conn):
        if user_id is None:
            return {row[0] for row in conn.execute(query)}
        with as_user(conn, user_id, groups):
            return {row[0] for row in conn.execute(query)}
