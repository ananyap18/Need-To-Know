"""The HR API refuses every request without a valid access token meant for it."""

from collections.abc import Callable

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from mockhr.app import REALM
from tests.conftest import KEYCLOAK_ISSUER, Token

OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)

BadHeader = Callable[[Token], dict[str, str]]


def _bearer(build: Callable[[Token], str]) -> BadHeader:
    return lambda token: {"Authorization": f"Bearer {build(token)}"}


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param(lambda _t: {}, id="no token"),
        pytest.param(lambda t: {"Authorization": f"Basic {t('alice')}"}, id="wrong scheme"),
        pytest.param(_bearer(lambda _t: "not-a-jwt"), id="garbage"),
        pytest.param(_bearer(lambda t: t("alice", exp=1)), id="expired"),
        pytest.param(_bearer(lambda t: t("alice", exp=None)), id="no expiry"),
        pytest.param(_bearer(lambda t: t("alice", iss="http://evil/realms/acme")), id="issuer"),
        pytest.param(_bearer(lambda t: t("alice", aud="account")), id="not for HR"),
        pytest.param(_bearer(lambda t: t("alice", typ="ID")), id="id token"),
        pytest.param(_bearer(lambda t: t("alice", key=OTHER_KEY)), id="someone else's key"),
        pytest.param(
            _bearer(
                lambda t: t("alice", key="secret-shared-key-32-bytes-long!", algorithm="HS256")
            ),
            id="hmac",
        ),
        pytest.param(_bearer(lambda t: t("alice", preferred_username=None)), id="no username"),
        pytest.param(
            _bearer(lambda t: t("alice")[: t("alice").rindex(".")] + ".AAAA"), id="bad signature"
        ),
    ],
)
@pytest.mark.parametrize("path", ["/pay", "/pay/alice"])
def test_requests_without_a_valid_token_are_refused(
    hr: TestClient, token: Token, headers: BadHeader, path: str
) -> None:
    response = hr.get(path, headers=headers(token))
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_health_needs_no_token(hr: TestClient) -> None:
    assert hr.get("/health").json() == {"status": "ok"}


def test_the_shared_tokens_come_from_the_realm_the_hr_service_trusts() -> None:
    assert KEYCLOAK_ISSUER == REALM
