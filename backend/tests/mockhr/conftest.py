"""Fixtures for the mock HR service: a client trusting the shared test signing key."""

from collections.abc import Callable, Iterator

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from mockhr.app import Settings, create_app
from tests.conftest import Token


@pytest.fixture(scope="session")
def hr(signing_key: rsa.RSAPrivateKey) -> Iterator[TestClient]:
    """The HR API, trusting only `signing_key`'s public half (no network, no Keycloak)."""
    public = signing_key.public_key()
    with TestClient(create_app(Settings(), resolve_key=lambda _token: public)) as client:
        yield client


@pytest.fixture(scope="session")
def pay_seen_by(hr: TestClient, token: Token) -> Callable[[str], set[str]]:
    def seen(username: str) -> set[str]:
        response = hr.get("/pay", headers={"Authorization": f"Bearer {token(username)}"})
        assert response.status_code == 200
        return {record["employee"] for record in response.json()}

    return seen
