"""Fixtures for the mock HR service: a signing key standing in for Keycloak's, and a client."""

import time
from collections.abc import Callable, Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from mockhr.app import REALM, Settings, create_app

Token = Callable[..., str]


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def token(signing_key: rsa.RSAPrivateKey) -> Token:
    """Build an access token as Keycloak would; keyword arguments override or drop claims.

    `token("alice")` is valid; `token("alice", aud="other")` changes a claim;
    `token("alice", exp=None)` leaves `exp` out; `key=` and `algorithm=` change the signing.
    """

    def make(username: str, *, key: Any = None, algorithm: str = "RS256", **claims: Any) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": REALM,
            "aud": ["mock-hr", "account"],
            "sub": f"id-{username}",
            "typ": "Bearer",
            "preferred_username": username,
            "iat": now,
            "exp": now + 300,
        }
        payload.update(claims)
        payload = {k: v for k, v in payload.items() if v is not None}
        return jwt.encode(payload, key if key is not None else signing_key, algorithm=algorithm)

    return make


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
