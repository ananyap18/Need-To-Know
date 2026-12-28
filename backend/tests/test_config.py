"""Settings that guard where users' tokens, traces and database connections may go."""

from typing import Literal

import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr, ValidationError

from ntk.config import Settings


@pytest.mark.parametrize(
    "url",
    [
        "https://hr.acme.example",
        "http://localhost:8100",
        "http://127.0.0.1:8100/",
        "http://[::1]:8100",
    ],
)
@pytest.mark.parametrize("field", ["hr_base_url", "ntk_trace_endpoint", "github_api_url"])
def test_hr_and_traces_go_over_https_or_to_this_machine(url: str, field: str) -> None:
    assert getattr(Settings.model_validate({field: url}), field) == url.rstrip("/")


@pytest.mark.parametrize(
    "url", ["http://hr.acme.example", "http://localhost.evil.example", "ftp://localhost", "hr:8100"]
)
@pytest.mark.parametrize("field", ["hr_base_url", "ntk_trace_endpoint", "github_api_url"])
def test_nothing_goes_elsewhere_in_the_clear(url: str, field: str) -> None:
    with pytest.raises(ValidationError, match=f"{field}[\\s\\S]*https"):
        Settings.model_validate({field: url})


HOSTED = "postgresql://owner:p%40ss@ep-x.us-west-2.aws.neon.tech/neondb?sslmode=require"


def test_the_hosted_database_needs_an_explicit_switch() -> None:
    """DATABASE_URL alone changes nothing: local tools and tests stay on the local database."""
    local = Settings(database_url=SecretStr(HOSTED), ntk_db="local", ntk_db_host="localhost")
    assert conninfo_to_dict(local.admin_conninfo())["host"] == "localhost"
    assert local.admin_url().host == "localhost"


def test_hosted_connections_use_the_url_and_require_tls() -> None:
    s = Settings(
        ntk_db="hosted",
        database_url=SecretStr(HOSTED),
        database_url_unpooled=SecretStr(""),
        ntk_hosted_api_db_password=SecretStr("api-pw"),
    )
    admin = conninfo_to_dict(s.admin_conninfo())
    assert admin == {
        "host": "ep-x.us-west-2.aws.neon.tech",
        "port": "5432",
        "dbname": "neondb",
        "sslmode": "require",
        "user": "owner",
        "password": "p@ss",
    }
    api = conninfo_to_dict(s.api_conninfo() or "")
    assert (api["user"], api["host"], api["sslmode"]) == (
        "ntk_api",
        "ep-x.us-west-2.aws.neon.tech",
        "require",
    )
    url = s.admin_url()
    assert (url.host, url.database, url.query["sslmode"]) == (admin["host"], "neondb", "require")
    assert "p@ss" not in str(url)  # SQLAlchemy hides the password


def test_hosted_connections_prefer_the_direct_endpoint() -> None:
    direct = HOSTED.replace("ep-x.", "ep-x-direct.")
    s = Settings(
        ntk_db="hosted",
        database_url=SecretStr(HOSTED),
        database_url_unpooled=SecretStr(direct),
    )
    assert conninfo_to_dict(s.admin_conninfo())["host"] == "ep-x-direct.us-west-2.aws.neon.tech"


def test_hosted_without_a_url_fails_clearly() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            ntk_db="hosted", database_url=SecretStr(""), database_url_unpooled=SecretStr("")
        ).admin_conninfo()


def _password_of(settings: Settings) -> str | None:
    conninfo = settings.api_conninfo()
    return str(conninfo_to_dict(conninfo)["password"]) if conninfo else None


@pytest.mark.parametrize(
    ("ntk_db", "hosted_password", "expected"),
    [
        ("local", "hosted-pw", "local-pw"),
        ("hosted", "hosted-pw", "hosted-pw"),
        ("hosted", "", None),  # never falls back to the local password
    ],
)
def test_the_hosted_api_login_has_its_own_password(
    ntk_db: Literal["local", "hosted"], hosted_password: str, expected: str | None
) -> None:
    settings = Settings(
        ntk_db=ntk_db,
        database_url=SecretStr(HOSTED),
        database_url_unpooled=SecretStr(""),
        ntk_api_db_password=SecretStr("local-pw"),
        ntk_hosted_api_db_password=SecretStr(hosted_password),
    )
    assert _password_of(settings) == expected
