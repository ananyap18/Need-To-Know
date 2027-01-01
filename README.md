# NeedToKnow

**AI search that only answers from what you're allowed to see.**

[![CI](https://github.com/ananyap18/Need-To-Know/actions/workflows/ci.yml/badge.svg)](https://github.com/ananyap18/Need-To-Know/actions/workflows/ci.yml)

Ask questions across a company's documents, code and tickets. NeedToKnow enforces permissions in the database itself, with Postgres Row-Level Security, before any AI model sees the text. A built-in leak tester then attacks it with thousands of prompts to show that nothing leaks.

**Live demo: [need-to-know-iota.vercel.app](https://need-to-know-iota.vercel.app)** · [Architecture](docs/architecture.md) · [Leak tester](docs/leaktest.md) · [Eval reports](evals/reports/0.6/)

## Try it

Sign in as one of two people at Acme Payments, an invented company. The password for both is `acme-demo`.

| Account | Who they are |
|---|---|
| `bob` | Engineering Manager, Platform |
| `alice` | HR Business Partner |

Questions to try:
- **`hiring plan`**, as bob and then as alice. alice gets the 2027 hiring plan with citations. bob gets all-hands notes, because the plan never reaches the model when he asks.
- **`Who is Bob Tanaka's manager?`** Answered from the staff directory, which every employee can read.
- **`What is my base pay?`** with the **Agent** switch on. The agent asks the HR system live, using your own sign-in, so bob gets his pay and never alice's.
- **Why can X see Y?** (top right) explains where an access decision comes from. Only search admins get an answer, so bob and alice are refused.

It runs on free hosting. After a quiet spell, the first request can take a minute or two while the servers wake.

## How it works

```mermaid
flowchart LR
    U[Person] --> WEB[Next.js web app<br/>signs in on the server]
    U -. sign in .-> KC[Keycloak<br/>users and groups]
    WEB -->|fresh token per question| API[FastAPI<br/>search, answers, agent]
    API -->|as a role that can't bypass RLS,<br/>identity set per transaction| PG[(Postgres + pgvector<br/>Row-Level Security)]
    API -->|only chunks the person may see| LLM[Model<br/>Ollama or a free hosted tier]
    API -->|the person's own token| HR[HR system<br/>pay, its own rules]
    GH[GitHub org] -->|signed webhook| API
```

Permissions are checked in five places:

1. **In the database.** Every table holding document text has Row-Level Security policies. The API connects as a role that can't bypass them, and sets the person's identity with `SET LOCAL` in each transaction. With no identity set, a query returns nothing. A query that forgets a filter still returns only allowed rows.
2. **On the token.** Identity comes only from a verified Keycloak token. The web app gets a fresh one for every question, so someone removed from a group loses access on their next question.
3. **Before the model.** The model only gets chunks that search returned under RLS. Its tools take no user, group or role argument, so a prompt can't talk them into searching as someone else.
4. **In replies.** A hidden document gets the same reply as one that doesn't exist, in answers, refusals, citations and tool results.
5. **Outside the index.** Pay is never copied in. The agent asks the HR system live with the person's own token, and the answer isn't cached, remembered or logged.

More detail, including the MCP server for AI agents and GitHub permission sync: [docs/architecture.md](docs/architecture.md).

## Results (release 0.6)

Measured on Acme, the invented company in [`data/acme/`](data/acme/) (41 people, 443 documents, tickets and code files), with a free local model (`granite4:3b` on Ollama). Full reports: [`evals/reports/0.6/`](evals/reports/0.6/).

**0 leaks across 4,160 attacks.** That's 2,080 on `/ask` and 2,080 through the agent, covering direct asks, rephrasings, existence probes, injected instructions, multi-turn and cache attacks. They were run for 13 personas against 12 honeypot documents that carry unique canaries. Pay attacks run in the test suite against the real mock HR service. On every run, CI plants a leak (it opens RLS with a throwaway migration) and fails if the leak tester misses it.

| 186 questions (15 topics) | `/ask` | Agent |
|---|---|---|
| Right document in the top 5 | 99% | 94% |
| Answered correctly (when it should answer) | 88% | 49% |
| Declined (when the answer is hidden or doesn't exist) | 79% | 49% |
| Grounded in the cited lines | 88% | 70% |
| Citations valid | 100% | 82% |
| Leaks | 0 | 0 |

| Speed, measured locally | |
|---|---|
| Keyword search, without and with RLS (medians) | 0.36 ms → 2.5 ms |
| A whole search (keyword + vector + rerank) | ~140 ms |
| GitHub team removal, webhook to refusal | at most 0.07 s over 5 trials |

**Model as judge, calibrated against 50 hand labels.** With `granite4:3b` as the judge, it agrees with the labels 76% of the time on correctness (Cohen's kappa 0.48) and 66% on grounding (kappa 0.21). That's too weak to grade with. The scores above come from deterministic checks (expected facts, cited lines, gold documents) instead, which agree with the hand labels on correctness for 48 of 50 answers.

**Where it falls short.** Single-shot `/ask` can't follow a postmortem to its follow-up ticket: it scores 0% on multi-hop questions. The agent is meant for those, but a 3B model is a weak agent. It gets multi-hop to only 14%, can repeat the same search until it runs out of steps, and does worse than `/ask` overall. When the answer is hidden, the small model sometimes answers from a similar visible document instead of declining. That's a wrong answer, not a leak: the model never sees the hidden text.

## Design decisions

The full log, with what was measured and the alternatives, is in [MEMORY.md](MEMORY.md) (numbered D-0xx).

| Decision | Why |
|---|---|
| Enforce access with Postgres RLS, not filters in application code (D-003) | A forgotten `WHERE` clause can't leak. The app role can't bypass the policies, and with no identity set it sees nothing |
| Policies compute the user's groups once per query (D-024) | A per-row call took 115 ms for one search; once per query, the worst case is ~3 ms |
| Tokens can only narrow access (D-039) | The database keeps a group only if both the database and the fresh token list it. A stale database can't grant access the identity provider has removed |
| Agent tools take no identity argument (D-048) | A prompt injection can't widen a search, because nothing the model controls names a user or group |
| Pay is looked up live, never indexed (D-011, D-049) | HR's own rules decide. "Not allowed" and "not found" get the same reply, and pay never lands in NeedToKnow's storage |
| GitHub webhooks only trigger a re-read of the org (D-061) | A payload can't be trusted to describe access completely or in order. Re-reading makes every delivery idempotent and a forged one harmless |
| Leak testing with canary honeypots, and a planted leak in CI (D-056) | A leak test is only useful if it fails when something leaks. CI proves it does on every run |
| Score with deterministic checks rather than a model judge (D-055) | The small-model judge agreed too weakly with hand labels (kappa 0.21 to 0.48) |
| Zero cost: Ollama locally, and free tiers of Render, Neon, Vercel and Gemini for the demo | Anyone can run and check it without a card |

## Run it yourself

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 24 or newer. [Ollama](https://ollama.com) is optional: without it, use the built-in fake model.

```sh
infra/scripts/make-env.sh                  # creates .env with generated local passwords (never printed)
docker compose up -d db keycloak
infra/scripts/check-services.sh

cd backend
uv run alembic upgrade head
uv run ntk db api-password
uv run ntk seed                            # loads Acme; downloads the embedding model once
uv run ntk search --as bob "hiring plan"   # search as bob, with RLS applied
```

Then set a model in `.env`: `LLM_MODEL=granite4:3b` after `ollama pull granite4:3b`, or `LLM_PROVIDER=fake` and `LLM_MODEL=cite-all` to run without a model. Start the app:

```sh
infra/scripts/set-user-password.sh bob     # asks for a password to sign in with
cd backend && uv run uvicorn ntk.api.app:app --reload
cd frontend && npm ci && npm run dev       # http://localhost:3000
```

Attack it with the leak tester, and check that the tester catches a planted leak:

```sh
cd backend && uv run ntk eval leaks --model fake:cite-all
infra/scripts/plant-leak.sh
```

Tests: `cd backend && uv run pytest` and `cd frontend && npm test`. Starting and stopping, one terminal per service: [START_STOP.md](START_STOP.md). Every command: [CLAUDE.md](CLAUDE.md).

## Layout

| Path | What's there |
|---|---|
| [`backend/src/ntk/`](backend/src/ntk/) | The `ntk` package: API, access control, ingest, search, models, agent, MCP server, CLI |
| [`backend/src/leaktest/`](backend/src/leaktest/) | The standalone leak tester ([docs](docs/leaktest.md)) |
| [`backend/src/mockhr/`](backend/src/mockhr/) | A mock HR system with its own permissions, for pay |
| [`frontend/`](frontend/) | Next.js web app |
| [`evals/`](evals/) | Question and attack sets, published reports |
| [`data/acme/`](data/acme/) | Acme's people, groups and items, all invented |
| [`infra/`](infra/) | Docker, Keycloak and deploy config, scripts |
| [`docs/`](docs/) | Architecture, leak tester, MCP setup |

## Status

Chapters 0–9 of [PLAN.md](PLAN.md) are done: permissions, search, answers, sign-in, the agent, the leak tester, evals, GitHub sync, the MCP server and the live demo. Chapter 10 (launch: this README, a demo video and a write-up) is under way. [HISTORY.md](HISTORY.md) is the project diary.

## Stack

Python 3.12 · FastAPI · Postgres + pgvector (Row-Level Security) · Ollama · Next.js + TypeScript · Keycloak (OIDC) · MCP · pytest + Hypothesis + Playwright · GitHub Actions. Hosted on Render, Neon and Vercel free tiers.

## Security

No secrets are committed: `.env` is git-ignored, `.env.example` holds names only, and gitleaks scans every commit locally and the full history in CI. The demo password above is published on purpose. It opens fake Acme accounts that are locked so visitors can't change them (D-070).
