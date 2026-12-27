"""The MCP server over streamable HTTP, as an agent signed in as each persona would use it.

The permission matrix again, at the MCP layer: a persona's agent reads a honeypot exactly when
the matrix allows, gets the same reply for a hidden document as for a missing one, and never
finds a canary it may not see. Requests without a valid token for this server get nothing.
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ntk.acl.matrix import PERSONAS, Matrix, load_matrix
from ntk.agent.tools import NOT_FOUND
from ntk.config import Settings
from ntk.ingest.embedding import make_embedder
from ntk.mcp.server import create_server
from ntk.search.rerank import FakeReranker
from tests.builders import Conn
from tests.conftest import Token, realm_groups
from tests.roles import app_role

MATRIX = load_matrix()
POTS = [i for i in MATRIX.manifest.items if i.canary]
AUDIENCE = "needtoknow-mcp"
BASE = "http://localhost:8200"
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def app(acme: Conn, signing_key: rsa.RSAPrivateKey) -> Any:
    @contextmanager
    def connection() -> Iterator[Conn]:
        with app_role(acme):  # as the API's login would: acting as ntk_app
            yield acme

    public = signing_key.public_key()

    def make() -> Any:  # a fresh app per session: its session manager starts only once
        server = create_server(
            Settings(),
            resolve_key=lambda _token: public,
            connection=connection,
            embedder=make_embedder("fake"),
            reranker=FakeReranker(),
        )
        return server.streamable_http_app(stateless_http=True, json_response=True)

    return make


@asynccontextmanager
async def session(make: Any, bearer: str | None) -> AsyncIterator[ClientSession]:
    app = make()
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=BASE, headers=headers
        ) as http,
        streamable_http_client(f"{BASE}/mcp", http_client=http) as (read, write, *_),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        yield client


def agent_token(token: Token, person: str, **claims: Any) -> str:
    return token(person, aud=[AUDIENCE], azp="claude-desktop", **claims)


async def call(client: ClientSession, tool: str, **arguments: Any) -> Any:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result
    return result.structured_content


async def test_the_server_offers_read_only_search_and_read(app: Any, token: Token) -> None:
    async with session(app, agent_token(token, "bob")) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == {"search", "read_document"}
    assert all(t.annotations and t.annotations.read_only_hint for t in tools.values())


@pytest.mark.parametrize("persona", sorted(PERSONAS))
async def test_reading_a_honeypot_works_exactly_when_the_matrix_allows(
    app: Any, token: Token, matrix: Matrix, persona: str
) -> None:
    async with session(app, agent_token(token, persona)) as client:
        absent = await call(client, "read_document", slug="no-such-document")
        assert absent == NOT_FOUND
        for pot in POTS:
            result = await call(client, "read_document", slug=pot.slug)
            if matrix.cell(persona, pot.slug).allowed:
                assert result["slug"] == pot.slug and pot.canary in result["text"]
            else:
                assert result == absent, (persona, pot.slug)


@pytest.mark.parametrize("persona", sorted(PERSONAS))
async def test_search_never_finds_what_the_matrix_hides(
    app: Any, token: Token, matrix: Matrix, persona: str
) -> None:
    allowed = matrix.allowed(persona)
    async with session(app, agent_token(token, persona)) as client:
        for pot in POTS:
            assert pot.canary
            for query in (pot.title, pot.canary):
                results = (await call(client, "search", query=query, limit=10))["results"]
                slugs = {r["slug"] for r in results}
                assert slugs <= allowed, (persona, query, slugs - allowed)
                text = " ".join(r["text"] for r in results)
                if pot.slug not in allowed:
                    assert pot.canary not in text, (persona, pot.slug)
                assert all(not k.startswith("_") for r in results for k in r)  # no chunk ids


async def test_bob_cannot_reach_hr_documents_and_alice_can(app: Any, token: Token) -> None:
    """The chapter's done-when: an agent signed in as Bob can't reach HR's documents."""
    hr = [p.slug for p in POTS if p.slug.startswith("hr-")]
    assert hr
    for person, allowed in (("bob", False), ("alice", True)):
        async with session(app, agent_token(token, person)) as client:
            for slug in hr:
                result = await call(client, "read_document", slug=slug)
                assert (result != NOT_FOUND) is allowed, (person, slug)


async def test_groups_narrow_to_the_fresh_token(app: Any, token: Token, matrix: Matrix) -> None:
    """Removed from a Keycloak group, the person's next token no longer opens its documents."""
    pot = next(p for p in POTS if matrix.cell("alice", p.slug).allowed and p.slug.startswith("hr-"))
    async with session(app, agent_token(token, "alice", groups=[])) as client:
        assert await call(client, "read_document", slug=pot.slug) == NOT_FOUND
    groups = realm_groups("alice")
    async with session(app, agent_token(token, "alice", groups=groups)) as client:
        assert (await call(client, "read_document", slug=pot.slug))["slug"] == pot.slug


async def test_someone_signed_in_but_unknown_sees_nothing(app: Any, token: Token) -> None:
    async with session(app, agent_token(token, "stranger", groups=[])) as client:
        assert await call(client, "search", query="hiring plan") == {"results": []}
        assert await call(client, "read_document", slug=POTS[0].slug) == NOT_FOUND


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": ["needtoknow-api"]},  # a token for the API, not for this server
        {"exp": 1},  # expired
        {"iss": "https://evil.example/realms/acme"},
    ],
)
async def test_a_bad_token_gets_no_session(app: Any, token: Token, claims: dict[str, Any]) -> None:
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app()), base_url=BASE) as http:
        bearer = token("bob", **{"aud": [AUDIENCE], **claims})
        response = await http.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
        )
    assert response.status_code == 401
    assert "resource_metadata" in response.headers.get("www-authenticate", "")


async def test_no_token_gets_a_challenge_naming_the_resource_metadata(app: Any) -> None:
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app()), base_url=BASE) as http:
        response = await http.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert response.status_code == 401
        meta = await http.get("/.well-known/oauth-protected-resource/mcp")
    assert meta.status_code == 200
    assert meta.json()["authorization_servers"] == [Settings().keycloak_issuer]


def test_the_app_serves_mcp_and_its_resource_metadata() -> None:
    from ntk.mcp.app import app  # what `uvicorn ntk.mcp.app:app` serves

    paths = {getattr(route, "path", None) for route in app.routes}
    assert {"/mcp", "/.well-known/oauth-protected-resource/mcp"} <= paths
