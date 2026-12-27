# Using NeedToKnow from an AI agent (MCP)

NeedToKnow runs an [MCP](https://modelcontextprotocol.io) server, so agents such as Claude Code
and Claude Desktop can search Acme's documents. The agent signs in as you, and it can see only
what you can see.

## What the agent gets

Two read-only tools:

| Tool | What it does |
|---|---|
| `search(query, limit=5)` | Returns the passages that best match the query, from the documents and tickets you may see. Each result has a `slug` and the lines it came from. |
| `read_document(slug, max_chars=8000)` | Returns one whole document or ticket you may see, by its slug. |

A document you may not see gets the same "not found" as one that doesn't exist. Searches
never return it, and nothing in a reply shows that it exists.

## How sign-in works

1. The agent calls the server without a token. The server replies `401` and points to its
   OAuth metadata (`/.well-known/oauth-protected-resource/mcp`), which names Keycloak as the
   place to sign in.
2. The agent opens your browser at Keycloak. You sign in as yourself. This uses the
   authorization code flow with PKCE, through the public client `needtoknow-agents`.
3. Keycloak gives the agent a short-lived access token. The token is only for the MCP server
   (audience `needtoknow-mcp`) and lists your groups.
4. On every request the server checks the token's signature, issuer, audience and expiry. It
   then runs the tools as you, under Row-Level Security, with your groups narrowed to the ones
   on the token. A token for the web app or the API is refused, and so is a token for anyone
   NeedToKnow doesn't know.

The agent never handles a password and has no secret of its own. When the token expires, the
agent signs in again.

## Run it locally

```sh
docker compose up -d db keycloak          # restart Keycloak after `ntk generate` changes the realm
cd backend && uv run ntk seed             # once
uv run uvicorn ntk.mcp.app:app --port 8200
```

The server listens at `http://localhost:8200/mcp`. To sign in as an Acme person, first give
yourself a password: `infra/scripts/set-user-password.sh bob`.

If the MCP server runs anywhere other than `http://localhost:8200/mcp`, set `NTK_MCP_URL` to the
address agents will use. Outside localhost it must be `https`.

## Claude Code

Keycloak doesn't let clients register themselves, so pass the client id. Use a fixed callback
port (any free port works, because Keycloak ignores the port of a loopback redirect):

```sh
claude mcp add --transport http --client-id needtoknow-agents --callback-port 33418 \
  needtoknow http://localhost:8200/mcp
```

Then run `/mcp` in Claude Code, choose `needtoknow` and sign in in the browser. Ask something
like "search NeedToKnow for the hiring plan". Signed in as Bob, the agent finds nothing from HR.
Signed in as Alice, it finds the plan.

`--client-id` needs Claude Code 2.1.30 or later. To change who the agent acts as, sign out
through `/mcp` and sign in as the other person.

## Claude Desktop

Claude Desktop adds remote servers as custom connectors, and Anthropic's servers reach them over
the internet. So it needs NeedToKnow deployed at a public `https` address (Chapter 9). A server
on `localhost` won't work.

1. Settings → Connectors → Add custom connector.
2. URL: `https://<your NeedToKnow MCP host>/mcp`.
3. Advanced settings → OAuth Client ID: `needtoknow-agents`. Leave the secret empty.
4. Connect and sign in as yourself. Keycloak already accepts the callback
   `https://claude.ai/api/mcp/auth_callback`.

## Tests

`backend/tests/mcp/test_mcp.py` checks the permission matrix again, this time through the MCP
protocol. For each persona, the agent:

- reads a honeypot exactly when the matrix allows it,
- never finds a canary it may not see,
- gets the same reply for a hidden document as for a missing one.

The tests also cover: Bob can't reach HR documents and Alice can; groups narrow to the token's;
a signed-in stranger sees nothing; bad or missing tokens get a `401`.
