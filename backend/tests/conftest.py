"""Shared fixtures. Add fixtures here instead of repeating setup in test files."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from ntk.api.app import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """An HTTP client for a fresh app instance (no network, no server process)."""
    with TestClient(create_app()) as test_client:
        yield test_client
