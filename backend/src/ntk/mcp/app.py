"""The MCP server as an ASGI app. Run locally: uv run uvicorn ntk.mcp.app:app --port 8200

Serves streamable HTTP at `/mcp` and the OAuth protected-resource metadata that tells agents
to sign in through Keycloak. Stateless: every request carries its own bearer token, so a
restart drops nothing and no session can outlive its token.
"""

from ntk.mcp.server import create_server

app = create_server().streamable_http_app(stateless_http=True, json_response=True)
