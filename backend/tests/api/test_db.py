"""The API's database access: its own login only, never the admin."""

import pytest
from pydantic import SecretStr

from ntk.api.db import DatabaseNotConfigured, connect_app, set_password_statement
from ntk.config import Settings
from tests.builders import Conn


def test_without_its_password_the_api_refuses_rather_than_falling_back() -> None:
    settings = Settings(ntk_api_db_password=SecretStr(""))
    assert settings.api_conninfo() is None
    with pytest.raises(DatabaseNotConfigured):
        connect_app(settings)


def test_the_api_conninfo_uses_its_own_login() -> None:
    conninfo = Settings(ntk_api_db_password=SecretStr("pw"), postgres_user="admin").api_conninfo()
    assert conninfo is not None and "user=ntk_api" in conninfo and "admin" not in conninfo


def test_the_password_statement_quotes_hostile_values(db: Conn) -> None:
    statement = set_password_statement("ntk_api", "x'; DROP TABLE document; --")
    assert (
        statement.as_string(db) == "ALTER ROLE \"ntk_api\" PASSWORD 'x''; DROP TABLE document; --'"
    )
    with pytest.raises(ValueError, match="empty"):
        set_password_statement("ntk_api", "")
