# CLAUDE.md — working agreement for AI agents (and humans)

## What this is
NeedToKnow: open-source, permission-aware AI search with a built-in leak tester. Zero cost. The plan is in `PLAN.md`.

## Start of every session
1. Read `PLAN.md` (current chapter and its first unchecked task), the newest entry in `HISTORY.md`, and `MEMORY.md`.
2. Work on the current chapter's branch (`chapter-N-<topic>`), never directly on `main`. Create it from an up-to-date `main` when the chapter starts.
3. Work on one task at a time. If a task needs more than a few small commits, split it in `PLAN.md` first.

## Non-negotiable rules
1. **Core invariant.** Postgres Row-Level Security enforces permissions on every table holding document content. The app connects as a role that can't bypass it and sets the user's identity with `SET LOCAL` inside each transaction; without an identity it sees nothing. Every query stays parameterized, because RLS stops forgotten filters, not SQL injection. The model only receives chunks the user may see. Responses never reveal that a hidden document exists. Any change to search, answers, agent tools, caching or memory must come with a leak test.
2. **No secrets in git.** Never write real values into tracked files. Real values live in `.env` (git-ignored); `.env.example` stays names-only. Never print secrets or tokens in logs or output. gitleaks must pass.
3. **Zero cost.** Only free tools, models and hosting tiers. Ask before adding anything that needs a card or a new account.
4. **Safe packages only.** Before adding a dependency, image, action or tool, check that it is widely used and actively maintained, that its source repo and publisher are the ones you expect (watch for look-alike names), and that it has a usable license. Prefer the standard library or what's already in the lockfile. Pin versions: lockfile for Python, digest for images, commit hash for actions. `pip-audit` in CI must pass.
5. **Reuse tests.** Use the permission matrix, shared fixtures and test data builders. Don't copy-paste setup; add a parametrize case or a builder instead. Unit and integration tests use the fake model, never a real one.
6. **Small commits** in Conventional Commits format: `type(scope): imperative summary` (72 chars max). Types: feat, fix, test, docs, refactor, chore, ci, build, perf. One logical change per commit; all checks pass on every commit. Commits made by Claude end with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
7. **Ask first** before pushing to `main`, merging a chapter branch into `main`, changing repo visibility, deploying, or deleting anything.

## End of every task
- Tick the box in `PLAN.md`.
- Add a short entry to `HISTORY.md`: what changed, why, what's next.
- Record decisions and gotchas in `MEMORY.md`.

## Commands (available once the Chapter 0 tooling task lands)
- Tests: `cd backend && uv run pytest`
- Search as a user (RLS applies): `cd backend && uv run ntk search --as bob "hiring plan"`
- Ask the agent as a user (RLS applies; prints each step; no pay lookups without a sign-in token): `cd backend && uv run ntk agent --as bob "how many vacation days carry over?"` (`--model gemini:gemini-3.5-flash-lite` or `ollama:granite4:3b`)
- Compare embedding models: `cd backend && uv run ntk eval retrieval` (downloads models once into `.cache/fastembed`; report in `evals/runs/`)
- Measure search and answer accuracy over the accuracy set (needs a seeded database; fails on any leak; Markdown and JSON in `evals/runs/`): `cd backend && uv run ntk eval accuracy --model ollama:granite4:3b` (repeatable; `--topic`, `--agent` to answer with the agent)
- Attack NeedToKnow with the leak tester (honeypot canaries; fails on any leak; report in `evals/runs/`): `cd backend && uv run ntk eval leaks --model fake:cite-all` (`--agent`, `--persona quinn`)
- Check the leak gate catches a planted leak (opens RLS with a throwaway migration; the leak test must fail): `infra/scripts/plant-leak.sh`
- Publish a release's eval reports (newest accuracy, leak and judge runs into `evals/reports/<release>/`; review, then commit): `cd backend && uv run ntk eval publish --release 0.6`
- Print a sample of the accuracy set to check by hand (reads seed files; `--topic multi-hop`, `--seed 2`): `cd backend && uv run ntk eval questions --sample 20`
- Time a GitHub team removal from webhook to enforcement (syncs the recorded org into the database; report in `evals/runs/`): `cd backend && uv run ntk eval freshness --trials 5`
- Time search with and without RLS: `cd backend && uv run ntk eval latency` (report in `evals/runs/`)
- Compare answer models (needs Ollama running locally): `cd backend && uv run ntk eval answers --model ollama:granite4:3b` (repeatable; report in `evals/runs/`)
- Set the API's database password from `.env` (after migrating; once per database): `cd backend && uv run ntk db api-password`
- Add names that `.env.example` gained to an existing `.env` (never prints values): `infra/scripts/make-env.sh --add-missing`
- Sync a GitHub org's access and documents (recorded responses in `data/github/`; links logins from `data/github/accounts.toml`; `ntk seed` already syncs the recorded org): `cd backend && uv run ntk github sync --dry-run` (drop `--dry-run` to write; `--api` reads a real org with `GITHUB_TOKEN` from `.env`)
- Run the GitHub worker (syncs on webhook requests and every org in `GITHUB_ORGS` on a timer; `--api` reads GitHub with `GITHUB_TOKEN`, `--once` for one round): `cd backend && uv run ntk github worker --interval 600`
- Explain a permission decision (admin only): `cd backend && uv run ntk acl explain --as bob --doc hr-hiring-plan` (omit `--doc` to list the user's groups)
- Run the mock HR service locally: `cd backend && uv run uvicorn mockhr.app:app --port 8100` (needs Keycloak for real tokens)
- Migrate the local database: `cd backend && uv run alembic upgrade head`
- Run a command against the hosted Neon database instead (production; never tests, `--replace` or `plant-leak.sh`): prefix it with `NTK_DB=hosted`, e.g. `cd backend && NTK_DB=hosted uv run alembic upgrade head`
- Give the hosted Keycloak its own login and database on Neon (once; password from `.env`'s `HOSTED_KEYCLOAK_DB_PASSWORD`): `cd backend && NTK_DB=hosted uv run ntk db keycloak`
- Load the Acme seed: `cd backend && uv run ntk seed` (also syncs the recorded GitHub org; `--replace` reloads it, deleting what's there; `--add-new` adds only items the database lacks, the way to update the hosted one; downloads the embedding model once into `.cache/fastembed`)
- Regenerate Acme's items and Keycloak realms after changing `org.toml` or `ntk/seed/generate.py`: `cd backend && uv run ntk generate`, then commit `data/acme/`, `infra/keycloak/realms/` and `infra/keycloak/hosted/`
- Write fuller text for Acme's documents and tickets with the local model (needs Ollama; incremental and resumable; `--limit 5`, `--slug`, `--kind`, `--retry-failed`, `--force`, `--prune`; commit `data/acme/rewrites/`): `cd backend && uv run ntk rewrite`. Run it again after `ntk generate` changed an item's text
- Run the API locally: `cd backend && uv run uvicorn ntk.api.app:app --reload` (then http://localhost:8000/health)
- Run the MCP server for agents (signs them in through Keycloak; setup for Claude Code and Desktop in `docs/mcp.md`): `cd backend && uv run uvicorn ntk.mcp.app:app --port 8200`
- End-to-end tests (needs `docker compose up -d db keycloak`, a seeded database and Chromium from `npx playwright install chromium`): `cd frontend && npm run e2e` (starts its own API on 8001 and web app on 3100; gives alice, bob, lucia and quinn throwaway passwords and removes them, replacing any you set)
- Print the permission matrix for some users as JSON (admin output): `cd backend && uv run ntk acl matrix --as bob --as quinn`
- Lint and format: `uv run ruff check . && uv run ruff format .`
- Types: `uv run mypy` (checks `src` and `tests`, as CI does)
- All pre-commit checks (from the repo root): `uv run --project backend pre-commit run --all-files`
- Install the git hooks once per clone: `uv run --project backend pre-commit install --install-hooks`
- Claude Code hook tests: `uv run --project backend pytest .claude/hooks`
- Open the hosted demo's shared accounts and lock the realm (bob and alice, published password; `--check` only reports): `python3 infra/scripts/hosted-demo-accounts.py`
- Let yourself sign in to the web app as an Acme user (asks for a password, never shows it): `infra/scripts/set-user-password.sh bob`
- Local services: `docker compose up -d db keycloak`, then `infra/scripts/check-services.sh`
- First time only: `infra/scripts/make-env.sh` creates `.env` with generated local passwords (never printed)

## Layout (target)
- `backend/`: Python package `ntk` (api, acl, ingest, search, llm, agent, audit, mcp, cli)
- `frontend/`: Next.js app
- `leaktest/`: standalone leak-testing package
- `evals/`: question sets, attack sets, reports (`evals/runs/` is git-ignored)
- `data/acme/`: seed data for the fake company
- `infra/`: Docker Compose and deploy config
- `docs/`: architecture and design notes
