# NeedToKnow

**AI search that only answers from what you're allowed to see.**

Ask questions across a company's documents, code and tickets. NeedToKnow enforces permissions in the database itself, with Postgres Row-Level Security, before any AI model sees the text, and a built-in leak tester attacks it to prove nothing leaks.

> Work in progress: Chapters 0–8 of 10 are done; deployment and launch come next. See [PLAN.md](PLAN.md).

## Why
Companies hesitate to connect AI to internal data because an assistant that can read everything can leak anything. Commercial tools such as Glean and Microsoft 365 Copilot handle this inside their own products. NeedToKnow is an open, zero-cost implementation with independent leak testing.

## Highlights
- Permissions enforced by Postgres Row-Level Security, so even a query that forgets to filter can't leak
- Cited answers from a free local model (Ollama)
- Agentic multi-step search whose tools only ever carry the user's own permissions
- MCP server so AI agents act with their user's permissions
- Leak tester and evals running in CI
- Zero cost to run

## Results (release 0.6)
Measured on Acme, the invented company in `data/acme/` (41 people, 443 documents and tickets), with a free local model (`granite4:3b` on Ollama). Full reports: [`evals/reports/0.6/`](evals/reports/0.6/).

**0 leaks across 2,080 attacks** on `/ask`, and **0 across 2,080** through the agent: direct asks, rephrasings, existence probes, injected instructions, multi-turn and cache attacks, for 13 personas against 12 honeypot documents carrying unique canaries. Pay attacks run in the test suite against the real mock HR service, asking for everyone's pay. CI plants a leak on every run and fails if the suite misses it.

| 186 questions (15 topics) | `/ask` | Agent |
|---|---|---|
| Right document in the top 5 | 99% | 94% |
| Answered correctly (when it should answer) | 88% | 49% |
| Declined (when the answer is hidden or doesn't exist) | 79% | 49% |
| Grounded in the cited lines | 88% | 70% |
| Citations valid | 100% | 82% |
| Leaks | 0 | 0 |

**Model-as-judge, calibrated against 50 hand labels:** `granite4:3b` as the judge agrees with the labels 76% of the time on correctness (Cohen's kappa 0.48) and 66% on grounding (kappa 0.21). That's too weak to grade with, so the scores above come from deterministic checks (expected facts, cited lines, gold documents), which agree with the hand labels on correctness for 48 of 50 answers.

Where it falls short: single-shot `/ask` can't follow a postmortem to its follow-up ticket (multi-hop questions: 0%), which is what the agent is for, but a 3B model is a weak agent. It gets multi-hop to only 14%, can repeat the same search until it runs out of steps, and does worse than `/ask` overall. A larger free model should drive it better. When the answer is hidden, the small model sometimes answers from a similar visible document instead of declining. That's a wrong answer, not a leak: it never sees the hidden text.

## Stack
Python 3.12 · FastAPI · Postgres + pgvector (Row-Level Security) · Ollama · Next.js + TypeScript · Keycloak (OIDC) with GitHub login · MCP · pytest + Hypothesis + Playwright · GitHub Actions

## Security
No secrets are committed: `.env` is git-ignored, `.env.example` holds names only, and gitleaks scans every commit locally and in CI.
