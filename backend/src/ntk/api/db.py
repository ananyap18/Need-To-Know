"""The API's database connections: always the `ntk_api` login, which can only act as `ntk_app`.

There is deliberately no fallback to the admin: without `NTK_API_DB_PASSWORD` the API can't
answer questions at all, rather than answering with Row-Level Security switched off.
"""

from typing import Any

import psycopg
from psycopg import sql

from ntk.config import Settings


class DatabaseNotConfigured(RuntimeError):
    """NTK_API_DB_PASSWORD is missing, so the API has no safe way to reach the database."""


def connect_app(settings: Settings) -> psycopg.Connection[Any]:
    """A new connection as the API's login role (acting as `ntk_app`)."""
    conninfo = settings.api_conninfo()
    if conninfo is None:
        raise DatabaseNotConfigured("NTK_API_DB_PASSWORD is not set; see .env.example")
    return psycopg.connect(conninfo, autocommit=True)


def set_password_statement(user: str, password: str) -> sql.Composed:
    """`ALTER ROLE ... PASSWORD ...`, quoted safely (the statement takes no parameters).

    The password is sent to the server; don't run this where statements are logged.
    """
    if not password:
        raise ValueError("empty password")
    return sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(user), sql.Literal(password))
