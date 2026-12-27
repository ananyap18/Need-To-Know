# Write-up drafts

Drafts for Chapter 10. Numbers in **[brackets]** come from the published 0.6 reports
(`evals/reports/0.6/`). Fill them in from there and don't round them up.

## LinkedIn post

I built NeedToKnow: open-source AI search over a company's documents, code and tickets that
only answers from what the person asking is allowed to see.

The usual way to add permissions to AI search is to filter results in application code. A
single forgotten filter then leaks everything. NeedToKnow puts the rule in the database instead:
Postgres Row-Level Security decides which rows of text the asking person may read, before any
model sees a word. The app connects as a role that can't bypass it. Without a signed-in
identity, a query returns nothing.

Then I tried to break it. A built-in leak tester hides canary strings in honeypot documents and
attacks the system **[N]** ways: direct asks, rephrasings, "does this exist?" probes, prompt
injection, multi-turn tricks, cached answers, and other people's pay. Result: **[0]** leaks. A
CI job also opens one hole on purpose to check the tester catches it.

What else it does:
- Cited answers from a free local model; every claim links to the lines it came from
  (search finds the right document in the top 5 for **[99%]** of questions).
- An agent for multi-step questions whose tools carry only the user's permissions. Pay is
  looked up live in the HR system with the user's own sign-in, never copied.
- A GitHub connector: teams and repository grants become permissions. A removal on GitHub is
  enforced **[0.07 s]** after the webhook.
- An MCP server, so agents like Claude Code act as their signed-in person: Bob's agent can't
  read HR documents, Alice's can.

Zero cost to run: open models, free tiers, no card.

Code: **[repo URL]** · 2-minute demo: **[video URL]**

## Resume bullet

Built NeedToKnow, an open-source, permission-aware AI search system:
- Enforced access with Postgres Row-Level Security across search, cited answers, an agent and
  an MCP server.
- Wrote a leak tester that found **[0]** leaks in **[N]** attacks.
- Measured **[99%]** top-5 retrieval, and enforcement of a GitHub access removal in
  **[0.07 s]**.

## Longer write-up (outline)

1. **The problem.** AI over internal data and why app-level filtering fails.
2. **The design.** RLS as the single permission check; identity from `SET LOCAL` inside each
   transaction; groups narrowed to a fresh token. See `docs/architecture.md`.
3. **Not leaking existence.** Hidden and missing documents look the same everywhere.
4. **Testing permissions once.** One permission matrix, run at every layer.
5. **Attacking it.** The leak tester's categories, and proving the gate with a planted leak.
6. **Real permissions.** GitHub's model mapped to groups, webhooks as triggers only, and the
   freshness numbers.
7. **Agents.** Tools without identity arguments, and MCP with per-person sign-in.
8. **What fell short.** Multi-hop questions in one shot (**[0%]**). The small model answering
   from similar documents the person may see: not a leak, but a wrong answer.
