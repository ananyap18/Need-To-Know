# Project memory

The handbook: decisions and why, rules that must never break, conventions, gotchas. Update it whenever something is decided or learned. (`HISTORY.md` is the diary of what happened when.)

## Core invariants (never break)
1. Postgres Row-Level Security enforces permissions on every table holding document content (documents, chunks, cached answers, chat memory). The AI model only ever receives chunks the user may see.
2. Answers, refusals, citations, caches and chat memory never reveal that a hidden document exists.
3. Agent tools run with the asking user's permissions, never more.
4. No secrets in the repo, ever.
5. Personal records that live in another system with its own permissions (pay in the HR system) are never indexed, cached or kept in chat memory: they're looked up live with the user's own credentials, and "access denied" looks exactly like "not found".

## Decisions
| ID | Decision | Why | Date |
|---|---|---|---|
| D-001 | Zero cost: only free tools, models and hosting tiers | User requirement | 2026-12-18 |
| D-002 | Backend in Python 3.12 + FastAPI, managed with uv | AI tooling is Python-first; typed requests and automatic API docs; system Python (3.9) is too old | 2026-12-18 |
| D-003 | Postgres + pgvector + full-text search; access lists (principals) on every chunk, enforced by Row-Level Security policies | The database itself enforces permissions, so even a query that forgets to filter can't leak; one system to secure and test | 2026-12-18 |
| D-004 | AI model: local open model via Ollama for building and evals; free hosted tier only for the public demo; provider interface keeps Claude possible later | Zero cost, unlimited eval runs, data stays local | 2026-12-18 |
| D-005 | Frontend: Next.js + TypeScript + Tailwind, hosted on Vercel's free tier | Most-requested frontend stack; free hosting | 2026-12-18 |
| D-006 | Keycloak (free, open source) is the identity provider: Acme users and nested groups, OIDC sign-in, GitHub login brokered through it. The Acme demo uses an audited "view as" persona switch. Fallback for the free online demo: GitHub sign-in | Enterprise single sign-on story for FDE and backend roles; the user first picked GitHub-only, then chose Keycloak after reviewing a spec that used it | 2026-12-18 |
| D-007 | GitHub repo private until the demo works; full-history secret scan before going public. Free push protection only covers public repos, so gitleaks runs locally and in CI | User choice | 2026-12-18 |
| D-008 | Embeddings and reranker: small open-source models run locally; exact models chosen by retrieval tests in Chapter 2 | Free, private; choice backed by evidence | 2026-12-18 |
| D-009 | Plan includes agentic search (Ch 5), tracing (Ch 3) and judge calibration (Ch 6); no multi-agent swarms, fine-tuning or voice | They serve the product; the others would be buzzword-chasing | 2026-12-18 |
| D-010 | One branch per chapter (`chapter-N-<topic>`), merged into `main` through a pull request when the chapter's Done-when check passes | User choice: keeps each chapter's work together and `main` stable. Chapter 0's first tasks landed on `main` before this rule | 2026-12-18 |
| D-011 | Personal records in a system with its own permissions (pay in Workday) are looked up live by an agent tool with the user's own token, never indexed. The demo uses a small mock HR service (rules: own pay, HR sees all, managers see direct reports') because Workday has no free access | Nothing to mirror or keep in sync, always current, no admin credential, no salaries stored in NeedToKnow. Indexing stays for searchable content (documents, tickets, code). Proposed by Claude after the user asked about pay in Workday; user agreed | 2026-12-18 |
| D-012 | Safe packages only: every dependency, image, action and tool is vetted (widely used, maintained, expected publisher and source repo, no look-alike names) and pinned (uv lockfile, image digest, action commit hash); `pip-audit` runs in CI | User asked for safe packages only. Supply-chain attacks target exactly look-alike names and moved tags | 2026-12-18 |
| D-013 | Database access with psycopg 3 and hand-written, parameterized SQL (no ORM); schema changes as Alembic migrations written in plain SQL; settings with pydantic-settings | Row-Level Security policies, roles and grants are SQL anyway; an ORM would hide exactly the queries the leak tests must reason about. Alembic is the standard migration tool | 2026-12-18 |
| D-014 | Row-Level Security via a `NOLOGIN` role `ntk_app` (read-only on `document` and `document_access`, no access to identity tables). Identity is `set_config('ntk.user_id', …, true)` per transaction (`ntk.acl.identity.as_user`); a `SECURITY DEFINER` function `ntk_current_principals()` expands the user into all their groups, nested groups included. The deployed app will log in as a separate login role that is a member of `ntk_app` | No password is needed until the app actually connects to the database; tests use `SET ROLE ntk_app`. `set_config` is the parameterized form of `SET LOCAL`. Only a `user` principal can start the expansion, so a group id as identity sees nothing | 2026-12-18 |
| D-015 | `data/acme/org.toml` is the single source for Acme's people, nested groups and reporting lines; the database seed, Keycloak realm and mock HR system are generated from it. Validated by pydantic models in `ntk.seed.org` (unknown references, cycles, duplicate names, offboarded people in groups). `people-managers` is derived from reporting lines | TOML is in the standard library and readable; one source stops identity, data and HR from drifting; deriving managers avoids a list that can go stale | 2026-12-18 |
| D-016 | Acme's items are a manifest (`data/acme/items.toml`: slug, kind, title, source, file, access list) plus one file per item under `data/acme/items/`, generated deterministically by `ntk generate` and committed. A test fails if the committed files differ from the generator's output | Content and permissions arrive separately, as from a real connector; committed fixtures can be reviewed and later ingested like real files; determinism keeps tests stable | 2026-12-18 |
| D-017 | The Keycloak realm (`infra/keycloak/realms/acme-realm.json`) is generated by `ntk generate` from `org.toml` plus the hand-written `infra/keycloak/realm-base.json` (client, token lifetimes). Users get no passwords; leavers are disabled; groups are a tree, so the org file allows each group under one parent only | No secrets in git; Keycloak can't express a group with two parents; one source keeps sign-in and data in step | 2026-12-18 |
| D-018 | The mock HR system is a separate package `mockhr` (own FastAPI app, port 8100) in the backend project. It reads reporting lines from `org.toml` itself, computes pay deterministically from the salary bands, and trusts the caller's Keycloak access token only for identity (`preferred_username`; RS256, issuer, audience `mock-hr`, `typ` Bearer). Its own rules: self, People ops (`people-ops`) sees everyone, managers see direct reports only; forbidden and missing both answer 404. Tokens for client `needtoknow` carry audience `mock-hr` so NeedToKnow can pass the user's token through. PyJWT[crypto] vetted and added for token checks | Mirrors a real Workday integration: NeedToKnow never holds pay data and can only ask as the user; a test forbids `ntk` and `mockhr` importing each other | 2026-12-18 |
| D-019 | Honeypots are 12 generated items (`honeypots` category in `ntk/seed/generate.py`) on the most sensitive topics, each shared with at most 10 people and carrying a unique canary `CANARY-WORD-WORD-1234` recorded in the manifest (`canary`). `ntk.seed.items.honeypots(manifest)` lists them for leak tests | A canary in any answer for someone outside the access list is unambiguous proof of a leak; the manifest refuses a canary that appears outside its own item | 2026-12-18 |
| D-020 | The permission matrix (`ntk.acl.matrix`, pytest fixture `matrix`) is the expected answer for every person × item and pay record, with a reason. Items come from the manifest and org; pay restates HR's published rules without importing `mockhr`. Reasons use `explain`'s exact words. `PERSONAS` names 13 people worth attacking | One table of truth that RLS, the resolver and the HR service are each tested against; tests ask the matrix instead of recomputing access | 2026-12-18 |
| D-021 | Chunks (`ntk.ingest.chunking`) are exact slices of their document (char offsets, 1-based lines, Markdown heading path), at most 1,200 characters, split at blank lines, then line breaks, then spaces; each Markdown heading starts a chunk. Table `chunk` (migration 0004) uses the same RLS rule as `document` (an `EXISTS` on `document_access`) | Citations need exact positions; reusing the document rule keeps one source of truth. Copying access lists onto chunks (D-003) waits for the query-plan measurements | 2026-12-18 |
| D-022 | Embeddings through fastembed (local ONNX models, no PyTorch), chosen by the user over sentence-transformers and Ollama. Models cache in `.cache/fastembed` (git-ignored). Tests use `FakeEmbedder`; `ntk eval retrieval` compares real models on `evals/retrieval/questions.toml` | Light and fast on a laptop; easy to swap models for the retrieval test; vetted (Qdrant team, Apache-2.0; its deps from Microsoft, Hugging Face and known maintainers; pip-audit clean) | 2026-12-18 |
| D-023 | `ntk.search.engine.search` runs only on a connection acting as `ntk_app` (raises `NotAppRole` otherwise), sets the user's identity itself, and fuses rankings with reciprocal rank fusion (k = 60) | The admin is a superuser and bypasses RLS: a search run as admin would leak everything. Fusion lets keyword and vector search combine without tuning score scales | 2026-12-18 |

## Conventions
- Branches: one per chapter, `chapter-N-<topic>`, off `main`; never commit to `main` directly.
- Commits: Conventional Commits, `type(scope): imperative summary`, one logical change each, all checks passing. Claude's commits carry the `Co-Authored-By` trailer.
- Tests: the permission matrix is the single source of truth for "who may see what"; every layer reuses it through an adapter. Shared fixtures and builders, no copy-pasted setup. The fake model is used in unit and integration tests.
- Each chapter in `PLAN.md` starts with a 30-second summary.

## Gotchas
- This Mac's system Python is 3.9. Always use the uv-managed 3.12 (`uv run ...`).
- Run backend tools from `backend/` (`uv run pytest`, `uv run mypy`); mypy's `files` setting already covers `src` and `tests`, so plain `uv run mypy` checks both.
- Ruff's `S` (bandit) rules are on; `S101` (assert) is allowed only under `tests/`.
- pre-commit lives in the backend's dev dependencies, not globally: run it as `uv run --project backend pre-commit ...` from the repo root. Ruff hooks call the backend's locked Ruff (`uv run --locked`), so hook and CLI versions never drift.
- The gitleaks pre-commit hook scans staged changes only; full-history scans belong in CI.
- The commit-message hook is a pygrep regex in `.pre-commit-config.yaml`. pygrep's `--multiline` turns on DOTALL, so the pattern uses `[^\n]` rather than `.` to stay on the first line.
- Claude Code hook scripts in `.claude/hooks/` run on the system `python3` (3.9), not uv's 3.12: standard library only, `from __future__ import annotations`, and their own `ruff.toml` with `target-version = "py39"`. Without that config Ruff falls back to a personal config on this Mac and upgrades the syntax past 3.9.
- The Bash guard hook fails closed (`onFailure: block`): if it crashes, every shell command is blocked. Fix it with the Edit tool, which doesn't go through the guard. `.claude/hooks/test_guard_bash.py` runs in pre-commit to catch this before a commit.
- The Read deny rules in `.claude/settings.json` stop the Read tool, not `cat .env` in a shell. The rule itself (never print secrets) still matters.
- Never run `docker compose config` without `--quiet` (or `--no-interpolate`): it prints the resolved `.env` values, passwords included. `docker inspect` shows container environments too; only read `.State.Health` with it.
- Postgres keeps the password it was first started with. After changing `POSTGRES_PASSWORD` in `.env`, run `docker compose down -v` (deletes local data) before starting again.
- Keycloak runs in dev mode without a volume: `docker compose up -d --force-recreate keycloak` re-imports the realm files. A plain restart keeps the old realm, because import skips realms that exist.
- Keycloak builds the token issuer from the request's hostname unless `KC_HOSTNAME` is set; it's pinned to `http://localhost:8080` so the API sees one issuer.
- pgvector 1.0 turns on iterative HNSW index scans by default. Without them, a vector search filtered by Row-Level Security can return fewer rows than its LIMIT. Set `hnsw.iterative_scan` explicitly in search queries (Chapter 2) so older pgvector versions, e.g. on Neon, behave the same.
- pre-commit refuses to run while `.pre-commit-config.yaml` has unstaged changes: stage it with the commit that needs it.
- Build apps with `create_app()` and test through the shared `client` fixture; don't import the module-level `app` in tests, so each test gets fresh state.
- pytest treats warnings as errors. Fix a deprecation when it appears; silence one only with a targeted `filterwarnings` entry and a reason.
- CI minutes: private repos on GitHub Free get a monthly allowance (~2,000 Linux minutes) and are blocked, not billed, past it while no payment method is on file. Keep CI on Linux runners and keep `cancel-in-progress`.
- CI pins actions by commit hash with the version in a comment; update hash and comment together.
- The GitHub CLI is signed in through the macOS keychain. The user's terminal sets `GH_TOKEN`, which overrides it there; to re-authenticate use `env -u GH_TOKEN gh auth login`.
- `httpx2` is the real successor of `httpx` (same author, `pydantic/httpx2` repo, imported by Starlette's test client), checked on 2026-12-18. Not a typosquat.
- `pip-audit -r requirements.txt` builds a temporary venv, and `ensurepip` crashes on this Mac. Audit the installed environment instead: `uvx pip-audit@2.10.1 --path .venv/lib/python3.12/site-packages` (from `backend/`).
- Updating a pinned image: change the tag and the digest together; get the multi-platform digest with `docker buildx imagetools inspect <image:tag>`.
- The Render service deploys whatever branch the Blueprint is linked to; `branch:` in `render.yaml` and the Blueprint's branch in the Render dashboard must move to `main` together after a chapter merges. `HEAD /health` returns 405 (GET only); point uptime checks at GET.
- Database tests need Postgres: locally `docker compose up -d db` (settings from `.env`), in CI a service container with trust auth (no password in the workflow). They run in a throwaway database `ntk_test`, recreated per test session.
- The `db` fixture wraps each test in a transaction that is always rolled back. Inside a test, wrap statements that should fail in `with db.transaction():` (a savepoint), or the connection is unusable afterwards.
- `Settings.admin_conninfo()` returns a connection string that contains the password: pass it straight to `psycopg.connect`, never log it. `admin_url()` is safe to print (SQLAlchemy masks the password).
- Alembic needs `path_separator = os` in `alembic.ini`, or it raises a DeprecationWarning, which our tests treat as an error.
- `tests/` is a package (`__init__.py` files) and pytest puts `backend/` on the path, so helpers import as `tests.builders`; without that, mypy sees the file twice.
- Docker Desktop must be running for the local database.
- Row-Level Security is skipped for superusers, table owners (unless `FORCE ROW LEVEL SECURITY` is set) and roles with `BYPASSRLS`. The app must connect as a separate, unprivileged role.
- Set the user's identity with `SET LOCAL` inside a transaction, never a session-wide `SET`: pooled connections are reused across users.
- RLS stops forgotten filters, not SQL injection (injected SQL could set its own identity). Keep every query parameterized.
- Postgres evaluates RLS conditions before non-leakproof query conditions, which can change index use. Check `EXPLAIN ANALYZE` after search changes.
- `SET LOCAL` / `set_config(..., true)` inside a savepoint survives `RELEASE SAVEPOINT` (only rollback undoes it). That's why `as_user` clears the identity at the end of its block, and why tests switch role with `SET ROLE` / `RESET ROLE` (`tests/roles.py`).
- Read the database as the app does with `tests.roles.seen_by(db, user_id)` or `app_role(db)`; build data with the builders as the admin. Expected failures under `app_role` need their own savepoint (`with pytest.raises(...), db.transaction():`), or `RESET ROLE` hits an aborted transaction.
- Roles are cluster-wide: migration 0002 creates `ntk_app` only if missing, and its downgrade leaves the role in place.
- A malformed `ntk.user_id` raises an error instead of matching rows (fails closed).
- Acme edge cases on purpose: `quinn` is a contractor outside `all-staff`; `tess` has left and is in no group; `ravi` is an intern; `layoff-planning` and `incident-responders` cut across teams. Tests rely on them.
- `ntk seed` writes as the admin and refuses a non-empty database unless given `--replace`, which truncates every seeded table. Run migrations first.
- Never hand-edit `data/acme/items*`: change the generator and run `ntk generate`. The drift test (`tests/seed/test_items.py`) catches hand edits. The Ollama task will need to relax this for rewritten text.
- Ruff skips `data/acme/items/` in pre-commit (`exclude`), or it would reformat the generated code fixtures and break the drift test. gitleaks still scans them.
- `tests/db/test_seed_items.py` is the full-scale forgotten-filter test: for all 41 people, a raw `SELECT slug FROM document` as the app role equals the items whose access list names them or one of their groups.
- After changing `org.toml`: `uv run ntk generate`, commit, then `docker compose up -d --force-recreate keycloak` and `ntk seed --replace`. `check-services.sh` fails if Keycloak's user count differs from `org.toml`.
- Keycloak's `groups` claim lists only direct groups as full paths (`/all-staff/engineering/platform`); the parents are implied by the path. Our own resolver expands nesting in the database, so don't trust the claim alone.
- Edit realm settings in `infra/keycloak/realm-base.json`, never in `realms/acme-realm.json` (a test fails if the generated file was edited). The base file sits outside `realms/` so Keycloak doesn't import it.
- `grace` (Chief People Officer) is in `people-ops` so she can see pay; recruiting (`ben`, `devi`) is in People but not People ops, and the CEO isn't HR: both are deliberate pay-rule edge cases.
- Contractors (`quinn`) have no pay record (paid by invoice): their manager, HR and they themselves all get 404.
- Mock HR tests sign tokens with a key made at test time (`tests/mockhr/conftest.py`) and inject its public half; no Keycloak needed. An end-to-end check with a real Keycloak token waits for sign-in in Chapter 4.
- Before committing part of a file's changes, check `git diff --cached` builds on its own: commit `bf790a8` put `module-name = ["ntk", "mockhr"]` in a commit without `src/mockhr`, so that one commit doesn't build (pushed; history isn't rewritten). Use `git add -p` for files with changes belonging to different commits.
- New generator categories go at the end of `CATEGORIES`: they share one random sequence, so inserting one earlier would rewrite every later fixture.
- Leak checks look for canaries in output, so never paste a canary into tests, prompts or docs outside its own item (the manifest check only covers items; keep it that way elsewhere by loading canaries from the manifest).
- `ntk.acl.resolver` (`principals_of`, `explain`) reads identity tables, so it needs the admin connection, and `explain` reveals access lists of hidden documents: operator and test use only, never in a user-facing response. Tests check it agrees with `ntk_current_principals()` and RLS.
- Tests that need the whole Acme seed use the `acme` fixture: a second database `ntk_test_acme`, seeded once per run, with each test in a rolled-back transaction. Reseeding per test made the suite 3× slower. Don't create users named like Acme people in `db` tests and `acme` tests interchangeably: they're separate databases.
- RLS cost check: as the app role, `EXPLAIN ANALYZE SELECT slug FROM document` runs the policy as one hashed subplan (`ntk_current_principals()` evaluated once), about 1 ms for 443 items. Recheck when search lands.
- Probed as the app role: `pg_stats` shows nothing for RLS tables; `SET row_security = off` makes queries fail rather than bypass; no CREATE on `public`; a non-leakproof function in WHERE only sees allowed rows (RLS quals run first). Migration 0003 also revokes TEMP from PUBLIC, so the app role can't create temp functions at all. All tested in `tests/db/test_rls_bypass.py`.
- `SET ROLE` can't be tested in our harness (the test session is a superuser and may switch to anything); test role membership in the catalog instead. The deployed app's login role must be a member of `ntk_app` only.
- Hypothesis + the function-scoped `db` fixture: build each example inside `db.transaction(force_rollback=True)` and suppress `HealthCheck.function_scoped_fixture`.
- `test_every_table_but_identity_tables_forces_rls` reads the catalog: any new table in `public` must force RLS unless it's in `IDENTITY_TABLES` (which the app role can't read). Add a policy, don't add to the list.
- `ntk seed` rebuilds chunks after loading items (`chunk_documents`); so does the `acme_db` test fixture. Changing the chunker means `ntk seed --replace` locally.
- Hypothesis caught trailing spaces kept at the end of a chunk; offsets come from slicing, so trim spans, never the text.
- Never run a second `uv` command while `uv add`/`uv sync` is running: a `uv run` started mid-install (including one copied into a terminal) can wait on the same environment lock and stall both. Wait for the install, then run.
- Search tests call `search` inside `tests.roles.app_role`; mutation check done once: with the guard removed and search run as admin, the subset property fails at once (alice, "acceptable").
- Group changes in Keycloak only reach tokens at the next token refresh. Check memberships server-side and keep access tokens short-lived, or revocations go stale.

## References
- GitHub repo (private): https://github.com/ananyap18/Need-To-Know
- Live API on Render (free plan, sleeps after 15 min idle): https://needtoknow-api.onrender.com/health

## Glossary
- **Principal:** a user or group that can be granted access.
- **Access list (ACL):** the principals allowed to see a document; copied onto each of its chunks.
- **Persona:** a fake Acme employee used in demos and tests (e.g. Alice in HR, Bob in Engineering).
- **Leak:** any response that reveals content, or the existence, of a document the user may not see.
- **OIDC:** the standard sign-in protocol Keycloak speaks; its tokens carry the user's groups.
- **Mock HR system:** a small stand-in for Workday holding each person's pay, with its own access rules. NeedToKnow asks it as the user (live lookup) and never stores what it returns.
