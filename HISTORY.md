# History

The project diary: newest entry first, one entry per working session. (`MEMORY.md` is the handbook of decisions; this is what happened and when.)

## 2026-12-18 — pre-commit hooks
- **Done:** `.pre-commit-config.yaml` runs gitleaks (v8.30.0), large-file (500 KB), merge-conflict, YAML and TOML checks, Ruff lint and format, and a commit-message check (Conventional Commits, first line at most 72 characters). pre-commit itself is a backend dev dependency, so its version is locked.
- **Verified:** a staged fake GitHub token is blocked; bad and over-long commit subjects are rejected; merge subjects pass.
- **Next:** agentic harness: `.claude/settings.json`, `/next` and `/chapter-summary` commands, a `reviewer` subagent.

## 2026-12-18 — Backend tooling
- **Done:** `backend/` is a uv project (package `ntk`, Python 3.12) with Ruff (lint, including bandit security rules, plus format), strict mypy over `src` and `tests`, and pytest + Hypothesis. Two starter tests cover the version and the `ntk` command. All checks pass.
- **Next:** pre-commit hooks: Ruff, gitleaks, commit-message format, large-file and merge-conflict checks.

## 2026-12-18 — Plan updated: Row-Level Security and Keycloak
- **Row-Level Security:** Postgres RLS now enforces permissions on every table holding document content, so even a query that forgets to filter can't leak. The app uses an unprivileged role, sets the user's identity per transaction with `SET LOCAL`, and sees nothing without one. Search query plans get checked with `EXPLAIN ANALYZE`.
- **Keycloak is back** as the identity provider (Acme users and nested groups, OIDC sign-in), with GitHub login brokered through it. The user first picked GitHub-only, then chose Keycloak after reviewing a spec that used it. Fallback for the free online demo: GitHub sign-in.
- **Acme data** now includes mock tickets and code as well as documents.
- **Next:** Chapter 0 tooling (unchanged).

## 2026-12-18 — Project chosen, plan written, Chapter 0 started
- **Chose the project:** NeedToKnow, permission-aware AI search with a built-in leak tester, at zero cost.
- **Market check:** Glean, Microsoft 365 Copilot, Google Gemini Enterprise, Atlassian Rovo, Amazon Q Business and open-source Onyx already exist. No independent test of how well they enforce permissions was found. Positioning: open source, independent leak testing, open permission sync, measured freshness.
- **Stack decided with the user** (details in `MEMORY.md`): Python 3.12 + FastAPI; Postgres + pgvector with access lists on every chunk; Ollama locally plus a free hosted model for the demo; Next.js + TypeScript; Sign in with GitHub only; repo private until the demo works.
- **Added to the plan after the user asked whether it covers current AI practice:** an agentic search chapter (permission-scoped tools, prompt-injection defence, memory re-checks), reranking, tracing, and calibration of the model-as-judge.
- **Done:** repo skeleton (`PLAN.md`, `CLAUDE.md`, `HISTORY.md`, `MEMORY.md`, `README.md`, `.gitignore`, `.env.example`).
- **Next:** Chapter 0 tooling: Python 3.12 + uv project, Ruff, mypy, pytest + Hypothesis, then pre-commit with gitleaks and a commit-message check.
