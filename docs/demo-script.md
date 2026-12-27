# Demo video script (2 minutes)

Five scenes: the same question for Bob and for Alice, why the difference, the leak tester, and
an agent over MCP. Timings are targets. Record at 1080p with a large font, and keep the terminal
at about 100 columns.

## Before recording

- `docker compose up -d db keycloak`, then `cd backend && uv run ntk seed`.
- Start the API, the web app and the MCP server:
  - `uv run uvicorn ntk.api.app:app`
  - `cd frontend && npm run dev`
  - `uv run uvicorn ntk.mcp.app:app --port 8200`
- Give yourself a password for Bob, Alice and Lucia: `infra/scripts/set-user-password.sh bob`
  (and the same for `alice` and `lucia`).
- Add the MCP server to Claude Code (`docs/mcp.md`) and sign in once as Bob.
- Run one question through the web app first, so the models are loaded and nothing stalls.
- Clear the terminal. Close every window that might show `.env` or a password.

## 1. The problem (0:00–0:15)

**Screen:** the title card, then the web app's sign-in page.

> "Companies want AI search over their documents, but an assistant that can read everything
> can leak anything. NeedToKnow only answers from what you're allowed to see, and it comes with
> a tester that attacks it to prove nothing leaks."

## 2. Bob vs Alice (0:15–0:50)

**Screen:** signed in as Bob (engineering manager, Platform). Ask: *"What's in the 2027 hiring plan?"*

> "Bob manages a Platform team. The hiring plan belongs to HR, so for Bob it doesn't exist. He gets no
> answer, and nothing in the reply hints that the document is there."

**Screen:** sign out, sign in as Alice (HR business partner), and ask the same question. Click a citation so the
source lines appear.

> "Alice is in HR. Same question, and now she gets a cited answer from the hiring plan. Every
> claim links to the exact lines it came from."

> "The filter isn't in the app code. Postgres Row-Level Security applies it before any model
> reads a word. Even a query that forgets to filter returns only what Alice may see."

## 3. Why? (0:50–1:05)

**Screen:** signed in as Lucia (search admin), open **Why can X see Y?** and ask about Bob and
`hr-hiring-plan`, then about Alice.

> "Admins can ask why. Bob: no group on the access list. Alice: through People Ops. The
> chain is the same one the database enforces."

## 4. The leak tester (1:05–1:35)

**Screen:** terminal, `uv run ntk eval leaks --model fake:cite-all` (show the start, cut to the
summary). Then `infra/scripts/plant-leak.sh` failing.

> "Honeypot documents hold canary strings. The leak tester asks for them thousands of ways:
> directly, rephrased, probing whether they exist, injected instructions, multi-turn tricks,
> cached answers, and other people's pay. Zero leaks. And to prove the gate works, this script
> opens one hole in the permissions. The test catches it and fails."

## 5. An agent as its person (1:35–1:55)

**Screen:** Claude Code, signed in to NeedToKnow as Bob. Ask: *"Search NeedToKnow for the 2027
hiring plan."* Then show the same request after signing in as Alice through `/mcp`.

> "AI agents connect through MCP. The agent signs in as its person, so Bob's agent can't
> reach HR either, and Alice's can. An agent never sees more than its user."

## 6. Close (1:55–2:00)

**Screen:** the README's results table and the repo URL.

> "Open source and free to run. Links below."

## Numbers to have on screen

Take these from the published 0.6 reports (`evals/reports/0.6/`), not from this script:

- leaks across the /ask and agent attack runs (0 expected);
- search: right document in the top 5;
- answers correct and grounded, and citations valid;
- how long a GitHub team removal takes to be enforced (`ntk eval freshness`).
