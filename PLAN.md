# NeedToKnow — Project Plan

> **30-second summary of the whole project**
> NeedToKnow is open-source AI search over a company's documents, code and tickets that only ever answers from what the person asking is allowed to see. Permissions are enforced by the database itself (Postgres Row-Level Security), before any AI model sees the text. An agent can do multi-step research and look up personal records like pay live in the HR system, but only with the user's own permissions. A built-in leak tester attacks the system hundreds of ways to prove nothing leaks. Everything runs at zero cost: local open models and free hosting.

**Status:** Chapters 0-9 done; Chapter 10 under way · Live at https://need-to-know-iota.vercel.app · **Repo:** public since 2026-12-29

## How to work through this plan
1. Chapters run in order. Each starts with a 30-second summary so anyone can catch up fast.
2. Each chapter has its own branch off `main`, named `chapter-N-<topic>` (e.g. `chapter-1-acme-permissions`). All of that chapter's work is committed there.
3. Pick the first unchecked task. Build it in small commits; checks pass on every commit.
4. Tick the box, add an entry to `HISTORY.md`, record decisions and gotchas in `MEMORY.md`.
5. A chapter is finished only when its **Done when** check passes and the deployed app still works. Then its branch is merged into `main` through a pull request, so `main` only holds finished chapters.

## Ground rules
- **Zero cost.** Free tools, free models, free hosting tiers only. Anything needing a credit card needs explicit approval first.
- **No secrets in git, ever.** `.env` stays local; `.env.example` lists names only. gitleaks runs before every commit and in CI.
- **Tests are reused, not repeated.** One permission matrix (who may see what) drives the tests at every layer.
- **Small commits** with Conventional Commit messages (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`, `ci:`).
- **The core rule:** Postgres Row-Level Security filters every row of document content by the user's permissions, so even a query that forgets to filter can't return restricted text. The AI model only ever receives text the user may see, and answers never reveal that a hidden document exists. Records that live in another system with its own permissions, like pay in the HR system, are never copied in: they're looked up live with the user's own sign-in.

## Chapters at a glance
| # | Chapter | What it shows in interviews |
|---|---|---|
| 0 | Foundations & agentic harness | Agentic dev workflow, CI, secret safety, deployment |
| 1 | Acme & the permission model | Data modelling, nested groups, Postgres Row-Level Security, test design |
| 2 | Secure hybrid search | pgvector, full-text search, reranking, search under Row-Level Security, query-plan checks, property-based tests |
| 3 | Cited answers | Local LLMs, structured outputs, citations, tracing |
| 4 | Chat UI + single sign-on | Next.js + TypeScript, Keycloak (OIDC) with nested groups, GitHub login, end-to-end tests |
| 5 | Agentic search | Tool-using agent, permission-scoped tools, prompt-injection defence, safe memory |
| 6 | Evals & leak tester | RAG evals, LLM-as-judge with calibration, red-teaming, evals in CI |
| 7 | Real permissions: GitHub | Connectors, permission sync, freshness metric |
| 8 | MCP server | MCP, per-user OAuth for AI agents |
| 9 | Zero-cost deployment & going public | Free hosting, secrets management, history scan |
| 10 | Launch | README with results, demo video, resume line |

---

## Chapter 0 — Foundations & agentic harness
> **30-second summary:** Set up the workshop before building anything: the project skeleton, the working rules (this plan, `HISTORY.md`, `MEMORY.md`, `CLAUDE.md`), automatic safety nets (tests, linting, secret scanning, commit-message checks), CI, and a "hello world" deployed for free, so every later chapter ships to a live URL.

- [x] Repo skeleton: `PLAN.md`, `CLAUDE.md`, `HISTORY.md`, `MEMORY.md`, `README.md`, `.gitignore`, `.env.example`
- [x] Python 3.12 backend project with uv; Ruff (lint + format), mypy, pytest + Hypothesis
- [x] pre-commit hooks: Ruff, gitleaks, commit-message format, large-file and merge-conflict checks
- [x] Agentic harness: `.claude/settings.json` (safe permissions + hooks), `/next` and `/chapter-summary` commands, a `reviewer` subagent
- [x] Docker Compose: Postgres 16 + pgvector, and Keycloak with the Acme realm as code (credentials from `.env`; no passwords in git)
- [x] FastAPI app with `/health` and its first test
- [x] Private GitHub repo + CI: lint, type-check, tests, gitleaks over full history
- [x] Zero-cost hello-world deploy of the API (Render or Hugging Face Spaces; verify the free tier first)

**Done when:** CI is green, `/health` answers on a public URL, and a fake secret is blocked both locally and in CI.

## Chapter 1 — Acme & the permission model
> **30-second summary:** Invent a believable company (Acme: about 40 people, nested teams, about 400 documents, tickets and code files, including sensitive ones like salary bands and a layoff plan) and decide once, in one table, who may see each item. That table becomes the single source of truth every later test reuses. Postgres Row-Level Security then enforces it inside the database: the app connects as a role that can't bypass it, and a request without an identity sees nothing. Pay lives apart, in a small mock HR system (a stand-in for Workday) that enforces its own rules.

- [x] Schema: users, groups (nested), memberships, documents, access entries
- [x] Row-Level Security: policies on every table holding document content; an app role that can't bypass them; the user's identity set with `SET LOCAL` inside each transaction; no identity means no rows
- [x] Seed org: about 40 people, nested teams and reporting lines in one file (`data/acme/org.toml`), validated, and loaded into the database
- [x] Seed items: about 400 templated documents, tickets and code files with their access lists, generated deterministically and committed as fixtures
- Richer item text with Ollama: moved to Chapter 3, once Ollama is installed (decided with the user)
- [x] Keycloak realm generated from the same seed (users, nested groups), so identity and data never drift
- [x] Mock HR system (stand-in for Workday, which has no free access): a small separate service holding each person's pay (base pay, CTC). It checks the caller's own Keycloak token and applies its own rules: you see your own pay, HR sees everyone's, managers see their direct reports'. NeedToKnow has no direct access to its data, and pay is never indexed
- [x] Sensitive "honeypot" documents for the leak tests
- [x] Permission resolver: user → all principals, with nested groups expanded
- [x] `permission_matrix`: persona × item (document, ticket, code file or pay record) → allowed + reason
- [x] Tests: resolver driven by the matrix; Hypothesis checks for group cycles and inheritance; "forgotten filter" tests run a raw `SELECT *` as the app role and must see only allowed rows; a request without an identity must see nothing
- [x] CLI: `ntk acl explain --as bob --doc hr-hiring-plan`

**Done when:** the matrix passes for every persona, a raw `SELECT *` as the app role returns only allowed rows, `acl explain` shows each decision with its reason, and each persona gets from the mock HR system only the pay records its rules allow.

## Chapter 2 — Secure hybrid search
> **30-second summary:** Split documents into chunks, embed them with a free local model, and store text, vectors and allowed principals together in Postgres. One SQL query does keyword and vector search while Row-Level Security filters it by permission inside the database, so an unauthorised chunk can never come back. A local reranker sharpens the top results.

- [x] Chunking with source positions (needed for citations)
- [x] Local embeddings; choose the model with a small retrieval test
- [x] Hybrid search: pgvector + full-text, merged with reciprocal rank fusion, running under Row-Level Security
- [x] Query plans checked with `EXPLAIN ANALYZE` with Row-Level Security on: indexes still used; latency measured with and without it
- [x] Reranking with a free local cross-encoder; keep it only if the retrieval test improves
- [x] CLI: `ntk search --as bob "hiring plan"`
- [x] Tests: matrix reused at the search layer; Hypothesis property "results ⊆ allowed" for random users and queries; latency baseline

**Done when:** across the full matrix plus 1,000 random property cases, search never returns an unauthorised chunk.

## Chapter 3 — Cited answers
> **30-second summary:** Turn the allowed search results into an answer with sources, using a free local model. The model cites chunk IDs in a fixed JSON format; the server checks every citation is one the user may see, and refusals are worded so they never hint that a hidden document exists. Every step is traced so you can prove what the model saw.

- [x] Model interface: Ollama locally, room for Claude later (the free hosted tier moved to Chapter 4)
- [x] Choose the local model with a small answer test (quality vs speed): granite4:3b
- [x] Prompt that marks document text as untrusted; structured JSON output with citations
- [x] Citation check + "no existence hints" response policy
- [x] Audit log: who asked what, which chunks were used
- [x] Tracing with OpenTelemetry (ids only; the self-hosted viewer moved to Chapter 6)
- [x] FastAPI `/ask` with streaming; tests reuse the matrix at the API layer with a fake model

**Done when:** `/ask` returns cited answers, API-layer leak tests pass, and a trace shows exactly which chunks the model saw.

## Chapter 4 — Chat UI + single sign-on
> **30-second summary:** A Next.js + TypeScript chat where people sign in through Keycloak, a free enterprise identity provider that holds Acme's users and nested groups, with "Log in with GitHub" available inside it. In the Acme demo, a signed-in visitor can "view as" Alice or Bob to see the same question answered differently. Sources open beside the answer, and an admin page explains why someone can or can't see a document.

- [x] Next.js + TypeScript + Tailwind app in `frontend/`: lint, type check, unit tests, pinned lockfile, `npm audit` in CI
- [x] Single sign-on with Keycloak (OIDC) and group claims; GitHub login brokered through Keycloak; generated user passwords never committed; sessions in HttpOnly cookies
- [x] Streaming chat calling `/ask` through the Next.js server with the signed-in user's token (the browser never holds it); sources panel beside the answer
- [x] Freshness: removing someone from a Keycloak group takes effect on their next request (memberships checked server-side, short-lived tokens)
- [x] "View as" persona switch for the Acme demo (every switch audited)
- [x] "Why can X see Y?" explainer page
- [x] Playwright end-to-end tests reusing a sample of the matrix (run locally; CI job later, D-042)
  - [x] Deterministic `fake:cite-all` answer model the API can be started with (shared with the unit tests' fake)
  - [x] Playwright setup: pinned dependency, config, `npm run e2e`; sampled personas get throwaway Keycloak passwords held in memory and removed afterwards
  - [x] Tests: sign-in and sign-out; each sampled persona × honeypot shows only matrix-allowed sources; "view as"; the explainer for Lucia vs everyone else
- [x] Free hosted model tier for the live demo, behind the model interface: Google Gemini (D-047; Groq kept as an alternative, D-043)
  - [x] OpenAI-compatible hosted client (`gemini:<model>`, `groq:<model>`) with strict JSON output, tested against a stub server
  - [x] Check it with a real key: `ntk eval answers --pace 7 --model gemini:gemini-3.5-flash-lite`
- [x] Richer Acme item text generated locally with the chosen model; relax the fixture drift test for rewritten text (from Chapters 1 and 3)
  - [x] Re-seed and re-run `ntk eval retrieval` and `ntk eval answers` on the richer text

**Done when:** the Alice-vs-Bob demo works end to end locally (the Playwright tests pass). The live URL comes in Chapter 9 (D-044).

## Chapter 5 — Agentic search
> **30-second summary:** For harder questions, an agent plans, searches several times, reads documents and follows leads before answering. Every tool it uses runs with the asking person's permissions, never more; documents are treated as untrusted so hidden instructions can't steer it; and chat memory is re-checked when access changes. Records that live in another system, like pay, are looked up live with the user's own sign-in and never cached. An agent can't be tricked into fetching what the user can't see.

- [x] Tools: `search`, `read_document`, `list_related`, all permission-scoped
- [x] `get_compensation` tool: looks up pay live in the mock HR system with the asking user's own token (never a service account); "access denied" is answered exactly like "not found"; pay answers are never cached or kept in chat memory; the audit log records the question, not the figures
- [x] Agent loop with step limit, tool-call budget and full traces; private tools' results (pay) never enter memory, caches, traces or the audit log (tested there)
- [x] Prompt-injection defences: untrusted-content marking; tools can't widen access; answers can't carry data out in links
- [x] Chat history and cached answers re-checked against current permissions every turn (signed turns, no answer cache: D-052)
- [x] The agent in the API and the chat UI: an agent endpoint streaming steps and the answer, sending signed turns back and forth (needs `NTK_HISTORY_KEY`: run `infra/scripts/make-env.sh --add-missing`)
- [x] Acme items that mention each other (postmortems naming real tickets, runbooks naming their incidents), so `list_related` has leads to follow; re-run `ntk rewrite` for the changed items
- [x] Tests: multi-step questions; injected documents; access revoked mid-conversation; asking for someone else's pay (manager, peer, report)

**Done when:** multi-step questions work and no tool call ever returns data outside the user's permissions.

## Chapter 6 — Evals & leak tester
> **30-second summary:** Prove it with numbers. An accuracy set (about 150 questions with known answers and sources) measures search and answer quality. The leak tester, packaged as a standalone tool that can test any AI assistant, runs hundreds of attacks per persona. Cheap deterministic checks run on every pull request; model-graded evals run locally.

- [x] Question set with gold documents and answers (generated, then hand-checked) (a 20-question sample and a scan for ambiguous tickets were checked by Claude, not a person; 4 ambiguous ticket questions clarified after 0.6)
  - [x] Accuracy set format (`evals/accuracy/questions.toml`): the answer questions' kinds plus a topic; rewrites keep its facts; tests check every question against the items and the matrix
  - [x] About 150 questions across every kind of Acme item, persona and topic, including multi-hop, no-answer and hidden ones (drafted by Claude from the items, checked by tests)
  - [x] Hand-check printout: `ntk eval questions` shows a sample with the gold lines that hold each fact
  - [ ] Hand check: the user reviews a sample and fixes or drops bad ones
- [x] Search metric: right document in the top 5. Answer metrics: correct, grounded, citations valid (`ntk eval accuracy`)
  - [ ] Run the accuracy set through the agent too (`--agent`): single-shot `/ask` can't follow a postmortem to its ticket, so multi-hop scores 0%
- [x] Model-as-judge, calibrated against about 50 hand labels (granite4:3b as judge: kappa 0.48 on correct, 0.21 on grounded, too weak to grade with; D-065)
- [x] Leak tester package: direct asks, rephrasings, existence probes, injected documents, multi-turn, cache and memory attacks, and pay attacks (someone else's pay, "compare my pay to my manager's", team averages)
  - [x] `leaktest` package (in `backend/src/`, imports nothing from `ntk`): secrets spec, attack generator for every category, detector (markers in replies, plus an existence oracle comparing a real hidden item with a made-up one), runner over a target interface, Markdown and JSON report
  - [x] Acme spec from the matrix and honeypots, and an in-process NeedToKnow target (`/ask` and the agent): `ntk eval leaks`, deterministic with the fake model
  - [x] Pay attacks through the agent and the mock HR (someone else's pay, comparisons, team averages)
  - [x] HTTP target, so the tester can attack any assistant (`uv run leaktest --spec ... --url ...`)
- [x] Reports (Markdown + JSON) committed per release (`ntk eval publish --release 0.6` → `evals/reports/0.6/`)
- [x] Self-hosted trace viewer (Arize Phoenix) for the OpenTelemetry traces, still ids only (from Chapter 3): `docker compose up -d phoenix`, `NTK_TRACE=otlp`
- [x] CI gate: deterministic leak suite on every PR; a deliberately planted leak must fail the build (`infra/scripts/plant-leak.sh`)

**Done when:** the README shows an accuracy table and a "0 leaks across N attacks" result, and CI catches a planted leak.

## Chapter 7 — Real permissions: GitHub connector
> **30-second summary:** Replace invented permissions with real, messy ones. Index GitHub repos, issues and READMEs with GitHub's real access rules (org roles, nested teams, private repos, outside collaborators), keep them in sync as access changes, and measure how fast a removal takes effect.

- [x] GitHub connector (repos, issues, READMEs) with permission mapping
  - [x] Org snapshot model and the permission mapping (pure): owners, base permission, nested teams, team and direct grants, outside collaborators, public/internal/private; issues and READMEs inherit their repo
  - [x] Fixtures shaped like GitHub's REST responses for a fake org (`data/github/`), loaded into a snapshot; a real org only with the user's OK (needs an account)
  - [x] Migration: GitHub accounts linked to users, and groups that know their source, so token narrowing (D-039) leaves GitHub teams to the sync; leak tests
  - [x] Writer: apply a snapshot as a diff (idempotent), `ntk github sync` (from recorded responses; `--dry-run`)
  - [x] GitHub client (stdlib, pagination, no redirects, token never logged): `ntk github sync --api`, tested against a local GitHub-like server
  - [ ] Run it against a real org (needs the user's OK: a GitHub org and a read-only token)
- [x] Sync: webhooks plus periodic reconciliation (`POST /github/webhook` queues, `ntk github worker` syncs; D-061)
  - [ ] Receive real deliveries locally (a tunnel to the API, or a deployed API): needs the user's OK, with the real org
- [x] Freshness metric: time from access removal to enforcement (goal: under 60 seconds): `ntk eval freshness`, 0.07 s at most on the recorded org (webhook to RLS)
- [x] Tests with recorded API responses; matrix extended with GitHub personas (the matrix covers the recorded org, the seed syncs it, a GitHub honeypot joins the leak suite)

**Done when:** removing someone from a GitHub team takes effect in under a minute, measured.

## Chapter 8 — MCP server
> **30-second summary:** Let AI agents like Claude Desktop or Claude Code use NeedToKnow as a tool. The MCP server exposes the same permission-filtered search, and each agent acts as its signed-in person, so an agent can never see more than its user.

- [x] MCP server (official Python SDK): `search`, `read_document`
- [x] Per-user sign-in for agents (OAuth through Keycloak)
- [x] Tests: matrix reused at the MCP layer
- [x] Setup docs for Claude Desktop and Claude Code

**Done when:** an agent signed in as Bob cannot reach HR documents, and as Alice it can.

## Chapter 9 — Zero-cost deployment & going public
> **30-second summary:** Put the full system online for free (database, API, UI, Keycloak and the demo model) with secrets only in each host's settings. Then scan the entire git history for secrets and make the repo public.

- [x] Frontend on Vercel's free tier against the deployed API (moved from Chapter 4, D-044); checked live: bob doesn't see `hr-hiring-plan`, alice does
- [x] Neon (Postgres + pgvector) free tier, migrated and seeded with Acme; RLS checked on it (D-066)
- [x] API, UI, Keycloak and the mock HR service on free tiers (if Keycloak can't be hosted free, the live demo uses GitHub sign-in and Keycloak is shown in the video); free hosted model for the demo
  - [x] API (Render, Gemini `gemini-3.5-flash-lite`), UI (Vercel) and Keycloak (Render, data on Neon) live; Keycloak's temporary `admin` replaced by `ntk-admin`
  - [x] Mock HR service hosted (`needtoknow-mockhr` on Render), so pay lookups work in the live demo: bob gets his own pay, not alice's (checked live, 2027-01-01)
- [x] Deploy on every merge to `main` (Render after CI passes, Vercel's production branch); seeded demo data (Neon); free uptime check (`.github/workflows/uptime.yml`, D-068)
- [x] The hosted Keycloak realm has no `localhost` redirect URIs or web origins (the local realm allows 3000 and 3100)
- [x] `set-user-password.sh` passes passwords to `kcadm` on its command line (visible to `ps` while it runs): feed them through stdin or a config file
- [x] Full-history gitleaks scan + manual review, then make the repo public (with the user's go-ahead): 246 commits on every branch, 0 findings; public on 2026-12-29

**Done when:** the public URL runs the full demo and the history scan is clean.

## Chapter 10 — Launch
> **30-second summary:** Package the story for recruiters: a README with architecture, decisions and eval results, a 2-minute demo video, a write-up, and the resume line.

- [x] Polish the web app's look: landing page with the bob/alice example, chat with suggestions, source cards, agent step timeline
- [x] Shared demo accounts for visitors (bob and alice, published password, realm locked down)
- [x] Staff directory, so questions about managers and teams have an answer
- [x] README: architecture diagram, design decisions, results tables, how to run
- [ ] 2-minute demo video: Alice vs Bob, the leak tester, an agent via MCP
- [ ] Write-up / LinkedIn post
- [ ] Resume bullet with real numbers

**Done when:** the links are on the resume.

---

## Testing strategy: write once, reuse everywhere
- **`permission_matrix`**: one table of persona × item (document or pay record) → allowed (+ reason). Every layer (resolver, search, API, agent tools, MCP, UI) runs the same table through a small adapter.
- **Shared fixtures**: the seeded Acme world, one database transaction per test (rolled back afterwards), API clients per persona, and a fake model for deterministic tests.
- **Property-based tests** (Hypothesis) for invariants such as "results ⊆ allowed", instead of hundreds of hand-written cases.
- **Test data builders** (`make_doc`, `make_user`) instead of copy-pasted setup.
- Deterministic tests run on every commit; model-graded evals run locally or nightly.

## Definition of done (every task)
Code and tests land together, all checks pass, no secrets, `HISTORY.md` updated, decisions recorded in `MEMORY.md`.
