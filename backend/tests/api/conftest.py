"""Shared API test setup: the app on the seeded Acme database, as the API's login sees it."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from ntk.api.app import Components, create_app
from ntk.api.db import DatabaseNotConfigured
from ntk.config import Settings
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel, Message
from ntk.search.rerank import FakeReranker
from tests.builders import Conn
from tests.fakes import decline
from tests.roles import app_role

Reply = Callable[[Sequence[Message]], str]


@dataclass
class Script:
    """What the fake model replies; tests swap it."""

    reply: Reply = decline
    calls: list[tuple[Message, ...]] = field(default_factory=list)

    def __call__(self, messages: Sequence[Message]) -> str:
        self.calls.append(tuple(messages))
        return self.reply(messages)


def unconfigured() -> Any:
    """A connection factory for an API whose database login isn't set."""
    raise DatabaseNotConfigured("no password")


@pytest.fixture
def script() -> Script:
    return Script()


def make_app(
    acme: Conn,
    signing_key: rsa.RSAPrivateKey,
    script: Script,
    settings: Settings | None = None,
    **overrides: Any,
) -> Any:
    @contextmanager
    def connection() -> Iterator[Conn]:
        with app_role(acme):  # as the API's login would: acting as ntk_app
            yield acme

    public = signing_key.public_key()
    kwargs: dict[str, Any] = {
        "resolve_key": lambda _token: public,
        "connection": connection,
        "components": Components(FakeModel(script), make_embedder("fake"), FakeReranker()),
    }
    kwargs.update(overrides)
    return create_app(settings or Settings(), **kwargs)


@pytest.fixture
def api(acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script) -> Iterator[TestClient]:
    with TestClient(make_app(acme, signing_key, script)) as client:
        yield client
