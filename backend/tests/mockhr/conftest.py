"""Fixtures for the mock HR service: a client trusting the shared test signing key."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Token


@pytest.fixture(scope="session")
def pay_seen_by(hr: TestClient, token: Token) -> Callable[[str], set[str]]:
    def seen(username: str) -> set[str]:
        response = hr.get("/pay", headers={"Authorization": f"Bearer {token(username)}"})
        assert response.status_code == 200
        return {record["employee"] for record in response.json()}

    return seen
