# NeedToKnow

**AI search that only answers from what you're allowed to see.**

Ask questions across a company's documents, code and tickets. NeedToKnow enforces permissions in the database itself, with Postgres Row-Level Security, before any AI model sees the text, and a built-in leak tester attacks it to prove nothing leaks.

> Work in progress: Chapter 0 of 10. See [PLAN.md](PLAN.md).

## Why
Companies hesitate to connect AI to internal data because an assistant that can read everything can leak anything. Commercial tools such as Glean and Microsoft 365 Copilot handle this inside their own products. NeedToKnow is an open, zero-cost implementation with independent leak testing.

## Planned highlights
- Permissions enforced by Postgres Row-Level Security, so even a query that forgets to filter can't leak
- Cited answers from a free local model (Ollama)
- Agentic multi-step search whose tools only ever carry the user's own permissions
- MCP server so AI agents act with their user's permissions
- Leak tester and evals running in CI
- Zero cost to run

## Stack
Python 3.12 · FastAPI · Postgres + pgvector (Row-Level Security) · Ollama · Next.js + TypeScript · Keycloak (OIDC) with GitHub login · MCP · pytest + Hypothesis + Playwright · GitHub Actions

## Security
No secrets are committed: `.env` is git-ignored, `.env.example` holds names only, and gitleaks scans every commit locally and in CI.
