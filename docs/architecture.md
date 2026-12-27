# Architecture

NeedToKnow answers questions from a company's documents, code and tickets. It only uses what
the person asking may see. The database enforces that rule itself, before any model reads a
word. This page shows the parts, how a question moves through them, and where each permission
check happens. The numbers in brackets (D-0xx) point to decisions in [MEMORY.md](../MEMORY.md).

## The parts

```mermaid
flowchart LR
    subgraph People
        U[Person in a browser]
        A[AI agent<br/>Claude Code / Desktop]
    end
    subgraph Identity
        KC[Keycloak<br/>users, nested groups]
    end
    subgraph NeedToKnow
        WEB[Next.js web app<br/>signs in on the server]
        API[FastAPI<br/>/ask, /agent, /admin/explain]
        MCP[MCP server<br/>search, read_document]
        AG[Agent loop<br/>tools act as the person]
        W[GitHub worker<br/>sync on webhook + timer]
    end
    subgraph Data
        PG[(Postgres + pgvector<br/>Row-Level Security)]
    end
    LLM[Model<br/>Ollama locally, Gemini free tier hosted]
    HR[HR system<br/>pay, own permissions]
    GH[GitHub org]

    U --> WEB -->|fresh access token| API
    A -->|token for the MCP audience| MCP
    U -. sign in .-> KC
    A -. sign in, PKCE .-> KC
    API --> AG
    API -->|as ntk_app + SET LOCAL identity| PG
    MCP -->|as ntk_app + SET LOCAL identity| PG
    AG --> PG
    AG -->|the person's own token| HR
    API -->|only chunks the person may see| LLM
    GH -->|signed webhook: queue only| API
    W -->|re-read org, diff| PG
    W --> GH
```

## Where permissions are enforced

1. **In the database.** Every table that holds document content has Row-Level Security policies
   (D-003, D-014). The API logs in as `ntk_api`, which can only act as `ntk_app`, a role that
   can't bypass RLS (D-031). Each transaction sets the person's identity with `SET LOCAL`.
   Without one, a query sees nothing. A query that forgets a filter still returns only allowed
   rows. Queries stay parameterized, because RLS doesn't stop SQL injection.
2. **On the token.** Identity comes only from a verified Keycloak token: signature, issuer,
   audience and expiry (D-032). The web app fetches a fresh token for every question, and the
   database narrows the person's Keycloak groups to the ones on that token. So someone removed
   from a group loses access on their next question (D-039).
3. **Before the model.** The model is only given chunks that search returned under RLS (D-027).
   The model can't widen a search, because its tools take no identity argument (D-048, D-051).
4. **In replies.** A hidden document gets the same reply as a missing one: in answers,
   refusals, citations, tool results and the MCP server. Replies never show that it exists.
5. **Outside the index.** Pay stays in the HR system. The agent asks HR live with the person's
   own token, and nothing from it is indexed, cached or remembered. For HR, "access denied" and
   "not found" look the same (D-011, D-049).

## A question, end to end

1. The person signs in on the web app. The Next.js server runs the authorization code flow with
   PKCE, and the browser never holds a token (D-037).
2. `POST /api/ask` forwards the question with a fresh access token, and the API verifies it.
3. Search runs as `ntk_app` under the person's identity. It combines full-text and vector
   search and reranks the results (D-023, D-025, D-028). Every hit is a chunk the person may see.
4. The model answers from at most 8 sources and must cite their lines. Citations are checked
   against the complete reply before anything is shown (D-027).
5. The answer is audited (who asked, which chunks the model was shown and which it cited) and
   streamed back (D-030).

The agent (`POST /agent`) does the same in several steps (`search`, `read_document`,
`list_related`, `get_compensation`). Every tool runs as the person (D-048, D-050). The MCP
server gives `search` and `read_document` to outside agents, each signed in as its own person
(D-063).

## Where access comes from

| Source | How it becomes access |
|---|---|
| Keycloak groups | The realm is generated from `data/acme/org.toml`; nested groups become principals (D-015, D-017) |
| Acme's documents and tickets | A manifest names each item's access list (D-016) |
| GitHub | Teams, repository grants and collaborators become groups; a signed webhook queues a re-read of the org, and the worker syncs it as a diff (D-059 to D-062) |
| Pay | Never copied: looked up live in the HR system (D-011) |

## How it's tested

- **One permission matrix** (`ntk.acl.matrix`) holds the expected answer for every persona and
  item (D-020). The resolver, search, API, agent tools and MCP server each run it through a
  small adapter.
- **The leak tester** (`leaktest`, D-056) plants canaries in honeypot documents and attacks with
  thousands of prompts: direct, rephrased, existence probes, injection, multi-turn, cache and
  pay. One leak fails the run, and a planted leak must fail it too (`infra/scripts/plant-leak.sh`).
- **Evals** measure search and answer accuracy over 186 questions (D-054, D-055). They also time
  how fast a GitHub removal takes effect: under 0.1 s from webhook to refusal, measured locally.
