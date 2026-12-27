"""The MCP server: `search` and `read_document`, as the signed-in person (D-063).

Agents (Claude Desktop, Claude Code, ...) connect over streamable HTTP with a Keycloak access
token for this server's audience, obtained by the person signing in (OAuth with PKCE). The
server is an OAuth resource server only: it verifies each token as the API does (RS256, the
realm's issuer, the audience, expiry), then runs the agent's own tools (`ntk.agent.tools`) as
the app role under that person's identity, with groups narrowed to the token's. So an agent
never sees more than its person, and the tools' arguments can't name anyone else.

Like the API, an unknown or hidden document gets the same "not found", and a signed-in person
NeedToKnow doesn't know sees nothing. Internal ids (chunk ids) never leave the server.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import anyio.to_thread
import jwt
import psycopg
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations
from pydantic import Field

from ntk.agent import tools
from ntk.agent.tools import INTERNAL, NOT_FOUND, JsonDict, ReadArgs, SearchArgs, ToolContext
from ntk.api.auth import InvalidToken, KeyResolver, identity_from, jwks_resolver
from ntk.api.db import connect_app
from ntk.config import Settings, get_settings
from ntk.ingest.embedding import Embedder, make_embedder
from ntk.search.rerank import Reranker, make_reranker
from ntk.seed.org import NAME

Connection = psycopg.Connection[Any]
ConnectionFactory = Callable[[], AbstractContextManager[Connection]]
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
INSTRUCTIONS = (
    "Search Acme's documents and tickets with the signed-in person's permissions. Results only "
    "ever include what that person may see; a document they can't see is reported as not found."
)


@dataclass(frozen=True)
class Caller:
    username: str
    groups: tuple[str, ...]


class KeycloakVerifier:
    """Accepts only valid Keycloak access tokens for this server's audience."""

    def __init__(self, resolve_key: KeyResolver, issuer: str, audience: str, resource: str):
        self._resolve_key = resolve_key
        self._issuer = issuer
        self._audience = audience
        self._resource = resource

    def _verify(self, token: str) -> AccessToken | None:
        try:
            who = identity_from(
                token, resolve_key=self._resolve_key, issuer=self._issuer, audience=self._audience
            )
        except InvalidToken:
            return None
        # Verified just above: read the remaining claims without checking the signature again.
        claims = jwt.decode(token, options={"verify_signature": False})
        return AccessToken(
            token=token,
            client_id=str(claims.get("azp") or "unknown"),
            scopes=str(claims.get("scope") or "").split(),
            expires_at=claims.get("exp"),
            resource=self._resource,
            subject=claims.get("sub"),
            claims={"iss": self._issuer, "username": who.username, "groups": list(who.groups)},
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        return await anyio.to_thread.run_sync(self._verify, token)  # may fetch the realm's keys


def _caller() -> Caller:
    token = get_access_token()
    claims = (token.claims or {}) if token else {}
    username, groups = claims.get("username"), claims.get("groups")
    if not isinstance(username, str) or not isinstance(groups, list):
        raise PermissionError("not signed in")  # the bearer middleware should have refused it
    return Caller(username, tuple(str(g) for g in groups))


def public(result: JsonDict) -> JsonDict:
    """Drop internal keys (`_chunk_id`, ...), at any depth."""
    out: JsonDict = {}
    for key, value in result.items():
        if key.startswith(INTERNAL):
            continue
        if isinstance(value, list):
            value = [public(v) if isinstance(v, dict) else v for v in value]
        elif isinstance(value, dict):
            value = public(value)
        out[key] = value
    return out


def create_server(
    settings: Settings | None = None,
    *,
    resolve_key: KeyResolver | None = None,
    connection: ConnectionFactory | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
) -> MCPServer[Any]:
    """The MCP server. Tests pass fakes; by default models load on the first search."""
    settings = settings or get_settings()
    verifier = KeycloakVerifier(
        resolve_key or jwks_resolver(settings.keycloak_jwks_url),
        settings.keycloak_issuer,
        settings.ntk_mcp_audience,
        settings.ntk_mcp_url,
    )
    server: MCPServer[Any] = MCPServer(
        "NeedToKnow",
        instructions=INSTRUCTIONS,
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=settings.keycloak_issuer,  # type: ignore[arg-type]
            resource_server_url=settings.ntk_mcp_url,  # type: ignore[arg-type]
            # KeycloakVerifier already refuses tokens without this server's audience (Keycloak
            # puts the client's audience in `aud`, not this URL).
            validate_token_resource=False,
        ),
    )

    @lru_cache(maxsize=1)
    def models() -> tuple[Embedder, Reranker | None]:
        return (
            embedder or make_embedder(settings.ntk_embedding_model),
            reranker if embedder else make_reranker(settings.ntk_reranker),
        )

    def run(caller: Caller, tool: Callable[[ToolContext], JsonDict], empty: JsonDict) -> JsonDict:
        with connection() if connection else connect_app(settings) as conn:
            row = conn.execute("SELECT ntk_user_id(%s)", [caller.username]).fetchone()
            if row is None or row[0] is None:
                return empty  # signed in, but not someone NeedToKnow knows: sees nothing
            emb, rr = models()
            ctx = ToolContext(conn, row[0], emb, rr, groups=caller.groups)
            return public(tool(ctx))

    @server.tool(annotations=READ_ONLY)
    async def search(
        query: str = Field(min_length=1, max_length=500, description="what to look for"),
        limit: int = Field(default=5, ge=1, le=10, description="how many passages to return"),
    ) -> JsonDict:
        """Passages that best match the query, among the documents and tickets you may see.
        Each result has a slug for read_document and the lines it came from."""
        caller = _caller()
        args = SearchArgs(query=query, limit=limit)
        return await anyio.to_thread.run_sync(
            run, caller, lambda ctx: tools.search_tool(ctx, args), {"results": []}
        )

    @server.tool(annotations=READ_ONLY)
    async def read_document(
        slug: str = Field(pattern=NAME, max_length=200, description="a slug from search"),
        max_chars: int = Field(default=8000, ge=200, le=20000, description="cut the text here"),
    ) -> JsonDict:
        """A whole document or ticket you may see, by its slug."""
        caller = _caller()
        args = ReadArgs(slug=slug, max_chars=max_chars)
        return await anyio.to_thread.run_sync(
            run, caller, lambda ctx: tools.read_document(ctx, args), NOT_FOUND
        )

    return server
