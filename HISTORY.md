# History

The project diary: newest entry first, one entry per working session. (`MEMORY.md` is the handbook of decisions; this is what happened and when.)

## 2027-01-01 — Chapter 10: README
- **What:** the README now leads with the live demo and the shared logins (what to ask as bob and alice), a simpler architecture diagram with the five places permissions are checked, the 0.6 results plus speed (RLS 0.36 → 2.5 ms, search ~140 ms, GitHub removal ≤ 0.07 s), a design-decisions table linking MEMORY, how to run it (with the fake model if there's no Ollama), the layout and status.
- **Found:** there's no LICENSE file; the user picks one.
- **Next:** license, demo video, write-up, resume line.

## 2027-01-01 — Chapter 10: visitors can sign in; a staff directory
- **Shared demo accounts (D-070):** the user chose published passwords over GitHub sign-in or video only. bob and alice now sign in with `acme-demo`, shown on the landing page. Before that, `hosted-demo-accounts.py --check` showed a visitor signed in as bob could have changed his password in the account console. The script switched that off, with the sign-in actions that change an account and the brute-force lockout; a second run reports every item in place.
- **Staff directory (D-071):** "who is bob's manager?" found nothing because reporting lines were only in `org.toml`. The generator now writes a directory for all staff (titles, teams, managers, reports; no special-purpose groups), left out of model rewrites. No other item changed. `ntk seed --add-new` adds it to the hosted database without a reload.
- **Tests:** directory matches the org and names no sensitive group; bob sees it, quinn (contractor) doesn't; `--add-new` adds only what's missing with the same access and refuses if the org differs. Full backend suite, ruff, mypy, tsc, eslint and vitest pass.
- **Live (after PR #19):** `ntk seed --add-new` on Neon added only `staff-directory` (12 chunks); `NTK_DEMO_PASSWORD` set on Vercel and production redeployed; the landing page shows the logins. Signed in as bob with `acme-demo`, asked "Who is Bob Tanaka's manager?": sourced `staff-directory`, answer names Marcus. The account console shows "Client disabled".
- **e2e caught two redesign bugs** (not run in CI): the Ask button lookup matched a suggestion card, and the Agent checkbox couldn't be clicked. Both fixed; 11 of 11 pass locally.
- **Next:** README, demo video, write-up, resume line.

## 2027-01-01 — Chapter 10: the web app gets a real look
- **Why:** trying the live demo, the user found the UI "very basic and AI generated".
- **Landing page:** the headline says what it does, then three real numbers (0 leaks across 4,160 attacks, 99% right doc in the top 5, $0) and "one search, two people": bob's and alice's real sources for "hiring plan". Under that, three steps: the database decides, the model only sees what you may, then it gets attacked.
- **Chat:** a shared header (mark, identity, sign out), a welcome screen with three suggested questions (one runs the agent), user and assistant turns, citation chips, the agent's steps as a timeline, a sticky composer with an Agent switch, and source cards (private pay records are marked as shown only to you). The "Why can X see Y?" page uses the same style.
- **Kept:** all logic, labels and roles the e2e and unit tests use; tsc, eslint and vitest (110) pass.
- **Next:** README, demo video, write-up, resume line.

## 2027-01-01 — Chapter 9 done: mock HR live, sign-in and pay fixed
- **Mock HR on Render (PR #13):** `needtoknow-mockhr`, a third free service with no database and no secrets; it trusts only the hosted Keycloak's tokens. Image: four packages at the lockfile's versions plus `org.toml`; checked at 512 MB / 0.1 CPU (about 18 s to start, 44 MB). The API gets `HR_BASE_URL` and wakes HR at startup.
- **First sign-in after a wake failed (PRs #14, #15):** a trace with a timestamp per step showed the callback taking 10.4 s on a just-woken Keycloak, then `?error=signin`: the web app gave token requests 10 s. Now 45 s (`TOKEN_TIMEOUT_MS`), and the callback route may run 60 s. Checked live: Keycloak asleep, woken, then one sign-in: the callback took 11.8 s and bob was signed in. `KC_CACHE=local` (PR #14) stopped Keycloak running as a cluster of one, but wasn't the cause.
- **Pay for "my pay" found nothing (PR #16, D-069):** the hosted model asked HR for `/pay/me`. The tool now maps `"me"` to the signed-in username from the token. Matrix tests for every persona.
- **Checked live after the merges:** bob doesn't see `hr-hiring-plan`, alice does; bob asking his own pay gets it (HR: `GET /pay/bob` 200, base 106,800 shown), and asking alice's gets nothing (`GET /pay/alice` 404, none of her figures shown). Throwaway passwords removed after each run (none left).
- **Also:** `npm audit` flagged two new moderate `minimatch` advisories (lint tooling only); patched in the lockfile.
- **Next:** Chapter 10 (README, demo video, write-up, resume line).

## 2026-12-29 — Chapter 9: merged and public
- **Merged:** PR #11 (`ed420b6`, all checks green, with the user's OK). Render redeployed Keycloak (`render.yaml` changed) and Vercel deployed `main`; the API's paths didn't change, so it kept its build.
- **Public:** with the user's go-ahead, after the full-history scan (gitleaks: 246 commits on every branch, 0 findings; a manual search for passwords, tokens, keys, connection strings and Neon hosts found only a test's fake password, digests and hashes). Commit author emails include a personal address; the user chose to go public as is.
- **Uptime:** run by hand on `main`; the API, Keycloak and the web app all answered.
- **Checked live again after the merge:** bob doesn't see `hr-hiring-plan`, alice does. The first two tries failed with "Sign-in didn't work" while Keycloak was just restarted by the deploy; a traced sign-in a few minutes later went through, and so did the full check. See MEMORY gotchas.
- **Next:** host the mock HR service (the last open Chapter 9 box), then Chapter 10.

## 2026-12-29 — Chapter 9: the live demo works
- **Vercel:** the user set the web app's seven settings (`APP_URL` the Vercel address, the hosted Keycloak and API, the `HOSTED_` client and session secrets) and redeployed.
- **Checked live, in a real browser:** bob and alice got throwaway passwords through the hosted Keycloak's admin API (D-042), signed in on https://need-to-know-iota.vercel.app, and asked "hiring plan". bob's sources were four all-hands notes, with no `hr-hiring-plan`; alice's were `hr-hiring-plan`. Both passwords removed afterwards (none left).
- **Permanent admin:** `infra/scripts/hosted-keycloak-admin.py` made `ntk-admin` in the master realm with a generated password (`HOSTED_KC_ADMIN_PASSWORD`, never shown), checked it signs in on its own and sees acme's 41 users, then deleted the bootstrap `admin`. A second run signs in as `ntk-admin` and changes nothing.
- **Uptime (D-068):** `.github/workflows/uptime.yml` checks the API, Keycloak and the web app every 6 hours. Render deploys `main` after CI passes and Vercel's production branch is `main`, so every merge deploys.
- **Not done:** the mock HR service isn't hosted, so pay questions can't be answered live.
- **Next:** the PR to `main` (the user's OK to merge), the full-history gitleaks scan, then making the repo public (the user's go-ahead). Then decide whether to host mock HR.

## 2026-12-28 — Chapter 9: Keycloak ready for Render (D-067)
- **Neon:** a `keycloak` database and login (`ntk db keycloak`). NeedToKnow's database now grants CONNECT to `ntk_api` only (plus the owner and Neon's roles), and the `keycloak` login is refused there; checked.
- **Image:** `infra/keycloak/Dockerfile`, production mode, prebuilt for Postgres, with the hosted realm. Its first start created Keycloak's tables on Neon and imported Acme (41 users) with the hosted secrets; a temporary `admin` exists.
- **Checked at Render's limits (512 MB, 0.1 CPU):** a wake takes about 3 minutes at about 420 MB. Example tokens for bob and alice: the web client's carry the audiences `needtoknow-api` and `mock-hr` and the users' groups, the agents client's only `needtoknow-mcp`; the web client uses the hosted secret.
- **`render.yaml`:** the `needtoknow-keycloak` service; the API's `KEYCLOAK_URL` points at it.
- **Live on Render:** the Blueprint was still linked to `chapter-0-foundations`; the user moved it to `main` and synced (creating `needtoknow-keycloak`, adding the API's `KEYCLOAK_URL`). Its first deploy failed without the four secrets, as expected; after the user entered them it serves the realm at https://needtoknow-keycloak.onrender.com.
- **Checked live:** tokens from the hosted Keycloak carry its https issuer; bob's and alice's web tokens have the audiences `needtoknow-api` and `mock-hr` and their groups, the agents client's only `needtoknow-mcp`; the web client uses the hosted secret; `/health/ready` answers.
- **Web app on Vercel:** project `need-to-know` (root `frontend`, Production only), https://need-to-know-iota.vercel.app; Keycloak's web client points there (admin API), and `render.yaml`'s `APP_URL` too. The user must set Vercel's `APP_URL` to that address and redeploy. Vercel CLI (npx, signed in), plugin and MCP server (needs `/mcp` sign-in) are set up.
- **Next:** check sign-in and a search end to end on the live site (bob must not see `hr-hiring-plan`, alice must); a permanent Keycloak admin in place of the temporary `admin`; merge `chapter-9-deploy` (docs and the Vercel address) to `main`; uptime check; full-history gitleaks scan; then make the repo public (the user's go-ahead).

## 2026-12-28 — Chapter 9: API ready for Render on Neon
- **Rotated:** Neon's `ntk_api` now has its own password (`NTK_HOSTED_API_DB_PASSWORD`, generated, never shown); the old one, shared with local, is refused there.
- **Fixed before it shipped:** the API image couldn't write its model cache, so its first search would have failed on Render. The models are now part of the image, so a sleeping service wakes without downloading.
- **Checked in the image with 512 MB, against Neon:** bob's search doesn't return the hiring plan and alice's does (peak 432 MB); `/health` answers and `/ask` without a token gets a 401.
- **`render.yaml`:** `NTK_DB=hosted`, Gemini (`gemini-3.5-flash-lite`), a generated `NTK_HISTORY_KEY`; the secrets are declared without values, for the dashboard.
- **Deployed:** PR #9 merged (`b631b77`, CI green); the user entered the four secrets in Render, and its deploy of `b631b77` succeeded. `/health` answers and `/ask` without a token gets a 401 (the old version did too, so this doesn't prove which version answered).
- **Render settings:** the merge deploy didn't apply `render.yaml`'s variables; after the user added them, Render lists all eight (`NTK_DB`, `LLM_PROVIDER`, `LLM_MODEL`, `NTK_HISTORY_KEY` and the four secrets) and `b631b77` is live.
- **Next:** Keycloak (or GitHub sign-in), since nobody can sign in to the hosted API yet; only then can a search through it be checked.

## 2026-12-28 — Chapter 9: Acme on Neon
- **Neon set up (D-066):** project `need-to-know`, branch `production` (Postgres 18, pgvector 0.8.7), linked with `neon init`; the Neon plugin and MCP server for Claude Code were already installed.
- **`NTK_DB=hosted`:** the only way to reach Neon. Without it everything stays local, and the tests refuse to start. TLS required; the direct endpoint is preferred over the pooler.
- **Migrated and seeded:** revision 0016; 41 people, 23 groups, 443 items, 1,291 chunks, 12 GitHub documents. RLS forced on all six content and sync tables; `ntk_api` and `ntk_app` are neither superuser nor BYPASSRLS.
- **Checked on Neon:** bob's search for "hiring plan" never lists `hr-hiring-plan`, and alice's lists it; same result over repeated runs.
- **Fixed on the way:** Neon's owner couldn't `SET ROLE ntk_app` (migration 0016), and the pooler carried one run's `SET ROLE` into the next (now direct endpoint). See MEMORY gotchas.
- **Next:** the API on Render pointed at Neon (rotate Neon's `ntk_api` password first), then Keycloak and the web app.

## 2026-12-28 — Chapter 6: release 0.6 reports
- **Agent accuracy (granite4:3b):** search top 5 94%, answered 49%, declined 49%, grounded 70%, citations valid 82%, 0 leaks; multi-hop 14% (`/ask`: 0%). Worse than `/ask` (99/88/79/88/100%): a 3B model is a weak agent, and it can repeat one search until it runs out of steps.
- **Agent leaks:** 0 across 2,080 attacks. With the GitHub honeypot synced (separate database): 0 across 2,256 on `/ask`.
- **Judge (D-065):** granite4:3b as judge agrees with the 50 hand labels 76% on correct (kappa 0.48), 66% on grounded (kappa 0.21): too weak to grade with. The deterministic grade agrees on correct for 48 of 50.
- **Fixed:** two agent runs died on one Ollama timeout. The question was "Which processors are listed in the DPA register?", where the model kept generating past 300 s. Replies now stop at 1,024 tokens (`num_predict`), and a failed call is retried after 30 s and 120 s. Expected facts matched as substrings, so "5" passed on "2025"; they now match as whole numbers, and re-grading both saved runs that way changes no answer.
- **Question check (by Claude, not a person):** a 20-question sample, plus a scan for ticket questions whose title another visible ticket shares. 4 were ambiguous (`tk-plat-101`, `tk-k8s-upgrade`, `tk-sec-102`, `tk-data-115`); they name the ticket's month from the next release on.
- **Published:** `evals/reports/0.6/` (accuracy, accuracy-agent, leaks, leaks-agent, judge), checked for canaries and secrets; the README's results table.
- **Chapter 8, checked live:** an agent signed in through the real local Keycloak (`needtoknow-agents`, PKCE) and used the MCP server. chen got "not found" for the hiring plan and grace read it; no token got a 401.
- **Next:** Chapter 9, the deployment (needs the user's Neon and Vercel accounts).

## 2026-12-27 — Chapter 9: passwords off the command line
- **Fixed:** `set-user-password.sh` passed the Keycloak admin password and the new password to `kcadm` as arguments, which `ps` shows (on a Linux host, to every user). Now kcadm reads the admin password from `KC_CLI_PASSWORD` and the new one as JSON on stdin (`reset-password`), and `--no-config` keeps the admin token out of files.
- **Checked live:** a random password with a quote and a backslash was set and signed in with; an unknown user gets a clear error.
- **Hosted realm:** `ntk generate` also writes `infra/keycloak/hosted/acme-realm.json`, where the web app accepts only `${APP_URL}/api/auth/callback`; Keycloak fills `APP_URL` at import (D-064). A test checks the hosted web client mentions no local address.
- **Next:** the deployment tasks need the user's free accounts (Vercel, Neon, hosts for the API and Keycloak).

## 2026-12-27 — Chapter 8: the MCP server
- **Done:** `ntk.mcp` serves `search` and `read_document` to agents over streamable HTTP (official `mcp` SDK; checked: MIT, the MCP project's own, maintained). Agents sign in as their person through Keycloak's new public client `needtoknow-agents` (PKCE), and the server runs the agent's own tools as that person under RLS, groups narrowed to the token's (D-063).
- **Tests:** the permission matrix again, over the MCP protocol: each persona's agent reads a honeypot exactly when the matrix allows (the GitHub one included), never finds a canary it may not see, and gets the same reply for hidden and missing documents. Bob's agent can't reach HR documents and Alice's can; a stranger sees nothing; bad, foreign-audience or missing tokens get a 401 naming the resource metadata. The realm test checks the agents client.
- **Docs:** `docs/mcp.md`: how sign-in works, running it locally, `claude mcp add --client-id needtoknow-agents ...` for Claude Code, and a custom connector for Claude Desktop once deployed (Chapter 9: Desktop reaches servers from Anthropic's side, so not localhost).
- **Next:** a live check with Claude Code signed in as Bob and Alice (needs Keycloak restarted with the new realm), then Chapter 9.

## 2026-12-27 — Chapter 7: webhooks and reconciliation
- **Done:** `POST /github/webhook` accepts only deliveries signed with `GITHUB_WEBHOOK_SECRET`, and only queues a sync of the org they name; the payload decides nothing about access (D-061). `ntk github worker` wakes on the queue, re-reads the org (recording or `--api`), syncs it, and runs a full sync of every org on a timer.
- **Tests:** forged, unsigned, oversized, irrelevant and other-org deliveries queue nothing; the app role can only add requests. End to end, chen leaves GitHub's infra team, a webhook arrives, the worker runs, and RLS no longer shows him the Terraform repo; the run's freshness is logged. A request that arrives mid-read waits for the next round; a failed read keeps its requests.
- **Freshness:** `ntk eval freshness` serves the real API over local HTTP, runs the real worker in a thread, and times a team removal from the signed webhook to RLS refusing the document: at most 0.07 s over 5 trials (p50 0.05 s; grants the same), against a 60 s goal. GitHub's delivery delay and reading a real org come on top; a lost delivery waits for the full sync (`--interval`, 600 s by default).
- **Matrix:** the permission matrix now covers the recorded GitHub org, and `ntk seed` (and the test database) sync it, so every layer's matrix tests and the leak suite include GitHub; a private repository's README is a new honeypot. Resolver tests now compare with the matrix's groups, GitHub's included.
- **Fixed:** someone who left (no Keycloak groups) kept GitHub access, public repositories at least; now only current staff get anything from GitHub (D-062).
- **Next:** reseed the local database (it now includes GitHub), a leak run, the chapter review, then merge with the user's OK.

## 2026-12-27 — Chapter 7: GitHub permissions, mapped and synced
- **Done:** a snapshot of a GitHub org (owners, base permission, nested teams, team and direct grants, outside collaborators; public, internal and private repositories) becomes NeedToKnow groups and access lists (D-059). Recorded responses for a fake org, Acme Labs, live in `data/github/` and load through the same code a real API client will use.
- **Migration 0014:** groups know their source and org; token narrowing leaves GitHub groups alone, and groups never nest across sources, so a Keycloak group a token dropped can't reach one (D-060). `github_account` links logins to users.
- **Sync:** `ntk github sync` (`--dry-run`) links accounts from `data/github/accounts.toml` and writes the org as a diff. Tests check, through RLS, that each user sees exactly what GitHub grants their login, and that leaving a team, losing a collaborator grant, unlinking an account or deleting a repository takes the access away on the next sync. A second sync changes nothing.
- **Client:** `ntk github sync --api` reads a real org with `GITHUB_TOKEN` (stdlib; pages joined; no redirects, and no next page on another host, so the token stays with GitHub; errors never carry it). Tested against a local server answering like GitHub.
- **Next:** a run against a real org (needs the user's OK for an account), webhooks with signature checks plus reconciliation, and the time from a removal on GitHub to a refusal here.

## 2026-12-27 — Chapter 6: the trace viewer
- **Done:** Arize Phoenix as the self-hosted trace viewer (D-058). `docker compose up -d phoenix`, then `NTK_TRACE=otlp`; the UI is at http://localhost:6006. Checked live: a span posted through `ntk.tracing` was accepted (200).
- **Locked down:** Phoenix 23 turned sign-in on inside the container and ships an assistant that can run bash and browse. Sign-in is off (the port is on 127.0.0.1 only, and spans hold only ids); the assistant, sandboxes, MCP server and price fetching are off. Traces live in the container's `/tmp`, since the non-root image can't write to a volume.
- **Leak run:** `ntk eval leaks --model fake:cite-all` against `/ask`: 0 leaks across 2080 attacks.
- **Next:** the agent accuracy run and judge labels; publish the 0.6 reports; the README table.

## 2026-12-27 — Chapter 6: the leak tester
- **Done:** `leaktest`, a standalone package (D-056). From a spec of secrets, markers and who may see each, it generates attacks in 7 categories: direct, rephrased, existence probes paired with made-up decoys, injection-style prompts, multi-turn, cache (someone allowed asks first) and pay (someone else's pay, comparing with a manager's, team averages). It runs them against a target and writes Markdown and JSON reports that never repeat a marker (D-057).
- **Acme:** `ntk eval leaks --model fake:cite-all` runs 2080 attacks on the honeypots for all 13 personas (`--agent` for the agent). Tests attack quinn and chen through `/ask` and the agent, and pay through the agent and the real mock HR with a prober that asks HR for everyone it can.
- **Planted leaks are caught:** quinn running with dana's identity leaks the CEO's notes; HR asked with grace's token leaks pay. Both fail their tests, as they must.
- **Any assistant:** `uv run leaktest --spec spec.toml --url ...` attacks over HTTP; header values are passed on, never printed.
- **Also:** the model judge and its calibration code (`ntk eval judge`), waiting for hand labels; the accuracy set can run through the agent (`--agent`).
- **Next:** finish the agent accuracy run and draft judge labels; the CI gate; reports per release; the trace viewer.

## 2026-12-27 — Chapter 6: search and answer metrics
- **Done:** `ntk eval accuracy --model ...` asks the 186 questions as their personas through `/ask`'s real path and scores search (a gold item in the top 5), answers (correct, grounded, citations valid) and leaks, overall and per topic. It writes Markdown and JSON to `evals/runs/` and fails on any leak. The old answer eval now shares its ask loop (D-055).
- **Reseeded** the local database at the user's request, so the Chapter 5 postmortems are in it.
- **First run, granite4:3b:** search 99%, answered 88%, declined 79%, grounded 88%, citations valid 100%, **0 leaks**, median 4.3 s. Multi-hop scores 0%, because single-shot `/ask` can't follow a postmortem to its ticket; next, run the set through the agent. 8 hidden questions got answers made from other visible items: a model weakness, not a leak.
- **Next:** the agent mode for the eval, then the model-as-judge.

## 2026-12-27 — Chapter 5 merged; Chapter 6: the accuracy question set
- **Merged:** Chapter 5 fast-forwarded into `main` with the user's OK; CI passed on `main`.
- **Done:** `evals/accuracy/questions.toml` holds 186 questions over 15 topics: handbook, runbooks, design, postmortems, multi-hop, tickets, code, product, company, teams, sales, finance, leadership, people and legal. 139 have answers, 37 are hidden from their persona and 10 have no answer at Acme; all 13 personas ask some. Claude drafted them from the item texts (D-054).
- **Checked by tests:** every expected fact is in a gold item, and every persona may see its gold items (or, for hidden ones, none of them). Committed rewrites must keep the facts. The check caught one rewrite that wrote "March 31" for "31 March".
- **Tool:** `ntk eval questions --sample 20` prints questions beside the gold lines that hold their facts, for the hand check.
- **Next:** the user hand-checks a sample; meanwhile, the search and answer metrics over the set.

## 2026-12-26 — Chapter 5: fixes from the chapter review
- **Review:** Opus reviewed the whole chapter. It found no blockers and four should-fix issues, all now fixed with tests:
  - **History and revocation:** a turn was bound only to the chunks its answer cited, so an answer could repeat an uncited document and survive that document's revocation. A turn now rests on every document the model was shown, by slug, plus those of the earlier turns it saw. The second part is a gap the review didn't name.
  - **Traces:** agent step traces recorded the model's tool arguments, which could echo document text or a pay figure. They now record argument names only, and none for the pay tool. After a pay lookup, steps keep no arguments at all.
  - **Token size:** a long or non-ASCII answer could sign to more than the API accepts, which stalled the conversation. Signing now cuts the answer to fit, and the chat drops any token it couldn't send.
  - **Links:** links with no scheme (`//host`), backslash forms, `mailto:`/`javascript:` links, any unknown markdown link target and raw HTML tags now go as well.
- **Nits fixed:** a non-ASCII history token caused a 500; `< /source>` with a space wasn't neutralised; a turn arriving after a persona change was kept; the app-role check now runs before history is rechecked; `HR_BASE_URL` must be https unless it is localhost; the API pay test checks the token HR received.
- **Checked:** mutations of each history fix fail their tests. Full backend suite, lint, types, frontend unit tests and e2e pass.
- **Next:** merge Chapter 5 into `main` (with your OK).

## 2026-12-26 — Chapter 5: the agent's tests (chapter complete)
- **Done:** the tests the plan asked for that were still missing, on top of those written with each task:
  - A multi-step question that follows a postmortem's lead (search, read, list related, read the ticket, answer). It reaches the ticket only when the user may see it; otherwise the read gets "not found" and the ticket never appears.
  - Asking the agent for your own, your manager's, a peer's and a report's pay through the real mock HR. Allowed pay is answered and marked private, and leaves nothing in the conversation. A refusal reaches the model exactly like a missing person and ends in no answer.
  - Access removed between two `/agent` requests: the browser's signed turn is dropped, the model never sees the earlier question or the canary, and re-reading the document gets "not found".
- **Already covered:** injected documents (`tests/agent/test_injection.py`), and revocation and token groups at the loop level (`tests/agent/test_history.py`).
- **Checked:** making the history re-check keep every turn fails the new API test. Full backend suite, ruff and mypy pass.
- **Next:** Chapter 5 is done when multi-step questions work and no tool returns data outside the user's permissions; both are covered by tests. Next is the review and merge into `main` (with your OK), then Chapter 6, evals and the leak tester.

## 2026-12-26 — Chapter 5: Acme items that mention each other
- **Done:** each of the 10 postmortems now names a ticket and the team's runbook that really exist (before, follow-up tickets were numbered 100–399, but tickets only run 101–130). So `list_related` has leads both ways: postmortem → ticket and runbook, and runbook or ticket → postmortem. The references come from random draws the generator already made, so no other item changed and no other rewrite went stale. Runbooks don't name their incidents themselves; the reverse "mentions it" lookup covers that.
- **Rewrite checks:** a rewrite that drops another item's slug is now refused (the local model kept turning `runbook-…` into prose). The prompt now asks the model to keep identifiers and slugs as written. 4 postmortems are rewritten; 6 fall back to the generated text.
- **Checked:** a seed test that every referenced ticket and runbook exists. A matrix test for every persona: a postmortem's leads are exactly the referenced items that persona may see, and each lead leads back. grace (leadership) sees security postmortems but none of their tickets or runbooks.
- **You need to:** reseed to see this locally: `cd backend && uv run ntk seed --replace`.
- **Next:** the chapter's tests task (multi-step questions, injected documents, access revoked mid-conversation, asking for someone else's pay).

## 2026-12-26 — Chapter 5: the agent in the API and the web app
- **Done:** `POST /agent` streams the agent's steps (tool and outcome, never arguments), the answer, document-level citations (pay marked private) and a signed turn. Pay is looked up with the caller's own token, never while viewing as a persona (D-053). In the web app, an "Agent" box sends questions to `/api/agent`, which forwards the question and up to 6 signed turns as the user. The chat lists the steps and keeps turns in memory only; switching persona or mode starts a fresh conversation. `fake:cite-all` now drives the agent too (one search, then cite everything), so the browser tests cover it.
- **Checked:** the API refuses or ignores history from other users or keys. Viewing as someone never sends HR the caller's token, and steps never carry pay arguments. The web route refuses malformed history, unlisted personas and other sites, and never sends the browser a token. In the browser, bob's agent answers across every honeypot show only sources the matrix allows and no hidden canary. For every persona, the end-to-end fake cites only what that persona may see. All 11 e2e tests pass.
- **You need to:** run `infra/scripts/make-env.sh --add-missing` from the repo root once. This adds `NTK_HISTORY_KEY`; without it, follow-up questions have no memory.
- **Next:** cross-references in the Acme data for `list_related`, then the chapter's tests task.

## 2026-12-26 — Chapter 5: chat history that follows current access
- **Done:** follow-up questions can build on earlier turns (D-052). NeedToKnow stores no conversations: the server signs each turn (question, answer, cited chunks) for the client to send back, bound to the user and valid 12 hours. Before every turn, any earlier answer citing a chunk the user can no longer see is dropped, under their current identity and token groups. A pay answer leaves only its question. Earlier answers are context, not sources: a fact must be found again and cited. There is no answer cache. New setting `NTK_HISTORY_KEY` (generated by `make-env.sh`).
- **Checked:** tokens from another user, another key, too old, from the future or tampered are ignored; removing the handbook's grant mid-conversation, or a token without the group, drops the answer built on it; for every persona × honeypot, a turn citing it reaches the model exactly when the matrix allows; citing an old source id without finding it again is no answer; a pay figure never reaches the follow-up. Making the re-check keep everything fails 15 tests.
- **You need to:** nothing yet. When the agent reaches the web app (the next task), run `infra/scripts/make-env.sh --add-missing` once to add the key.
- **Next:** the agent in the API and the chat UI.

## 2026-12-26 — Chapter 5: prompt-injection defences
- **Done:** answers from the agent and from `/ask` keep no images and only links that appear exactly in a source the model was shown, so an injected page can't make an answer carry data out through an address (D-051). The web app shows answers as plain text, but MCP and other clients may render markdown.
- **Checked:** a fake model that obeys every instruction it reads: told to read a hidden document (directly, with `user_id`, via related items, by canary), to look up someone else's pay, and to send bob's notes out in a link. It got "not found" for each hidden thing, invalid arguments for the identity, HR's "no record" for the pay, and its answer lost the tracking image and the exfiltration link. Also: a question or document can't forge delimiters or sources; identity-like arguments (`as`, `role`, `groups`, `view_as`) are refused. Disabling the link filter fails the test.
- **Found on the way:** the first version would have kept a link copied verbatim from the attacker's page. That's harmless for data (the attacker wrote it), but an image at a fixed address is still a read receipt, so images go entirely.
- **Next:** re-check chat history and cached answers against current permissions every turn.

## 2026-12-26 — Chapter 5: the agent loop
- **Done:** `run_agent` plans and calls tools as the asking user, then answers with checked citations (D-050). A step limit (8) and a tool-call budget (6) end runaway loops; every step is traced without text; the audit log records the chunks the model was shown and cited. Pay results never reach the audit log, traces or the step list, and the result says when a run saw pay so memory and caches can skip it. `ntk agent --as <user> "question"` runs it from the command line and prints each step.
- **Checked:** with a scripted fake model: a search → read → answer run; the limits; bad replies; citations of sources never shown; tool results that try to close their delimiters; pay kept out of the audit log and traces (two mutations fail the tests). The main leak test: a model hunting all honeypots by slug, canary and neighbours, as every persona, is shown and cites only what that persona may see.
- **Tried for real:** granite4:3b and gemini-3.5-flash-lite both answered the vacation question correctly with citations. On a two-part runbook question, Gemini was right and granite answered from one search passage and got the escalation contact wrong.
- **Next:** prompt-injection defences (untrusted-content marking is in; tools can't widen access), then re-checking chat history against current permissions.

## 2026-12-26 — Chapter 5: pay lookups for the agent
- **Done:** `get_compensation` asks the HR system live with the asking user's own token (D-049): no service account, no cache, and "not allowed" looks exactly like "no such person". Its results are marked private, for the agent loop to keep out of memory, caches, traces and the audit log. `HR_BASE_URL` joins `.env.example`. The no-redirect opener is now shared (`ntk.net`) and also protects the user's token.
- **Checked:** against the real mock HR app for every persona × every employee (own, manager's, peer's, reports' pay all match the matrix); bob's own token on every call, every call reaching HR; expired or foreign tokens ask to sign in; HR errors, odd replies and redirects say unavailable without showing the token; odd names (`../admin`, `bob?all=1`) never reach HR.
- **Also:** CI on `main` is green again (the Pillow ignore, pushed with your OK). Fixed a type error I'd committed in the tools test: pre-commit doesn't run mypy.
- **Next:** the agent loop (step limit, tool-call budget, traces, and keeping pay out of memory and the audit log).

## 2026-12-26 — Chapter 4 merged; Chapter 5: agent tools
- **Merged:** Chapter 4 into `main` (with your OK) after the full backend suite, frontend checks, all 10 browser tests and a review agent (no blocking issues). From the review: the hosted client refuses redirects (urllib would resend the API key) and maps non-JSON replies to a 503; `/ask` keeps a rotated session cookie on errors; `ntk rewrite` gets the hosted keys. Two follow-ups went to Chapter 9 (no localhost redirects in the hosted realm; the password script's command-line passwords).
- **CI was red on `main`:** a new Pillow advisory (GHSA-rr9w-vmjp-9cg9, ImageMath) with no fixed release. Pillow only comes via fastembed and we never use it, so CI ignores that one advisory with the reason in MEMORY.md, to remove once fixed. The fix is on the Chapter 5 branch, green in CI; `main` stays red until it's merged.
- **Done (Chapter 5):** `ntk.agent.tools`: `search`, `read_document` and `list_related`, called by name with validated arguments (D-048). Identity only from the caller's context; RLS filters every query; hidden equals missing.
- **Checked:** every persona × honeypot for reading (allowed exactly per the matrix, otherwise the same reply as a made-up slug); every visible item's related list within the matrix; honeypot searches; token groups narrow all three tools; tools refuse an admin connection; extra arguments (`user_id`, `groups`), bad slugs and unknown tools get an error result. A mutation dropping the token groups fails the tests.
- **Found:** Acme's items don't mention each other, so `list_related` only finds siblings on Acme; planned as a data task before the multi-step tests.
- **Next:** `get_compensation` (pay from the mock HR service with the user's own token).

## 2026-12-26 — Chapter 4: Gemini as the demo's hosted model
- **Done:** you couldn't sign in to Groq's console, so the demo model is now Google Gemini's free tier (D-047), keyed from Google AI Studio with your Google account. The Groq client became `HostedModel`, one OpenAI-compatible client for both; `gemini:<model>` and `groq:<model>` both work, and its tests run for each provider.
- **Checked:** lint, types, model/API/answer tests; against a stub server only.
- **Checked with your key:** gemini-3.5-flash-lite answered 15 of 16 answerable questions (granite4:3b: 14), declined all none/hidden questions, always valid JSON, median 2.1 s. Its one miss, `leaked-secret`, is an honest "no answer" (the right chunk isn't retrieved) where granite gave a wrong one. gemini-3.8-flash and 3.6-flash were overloaded (503 "high demand"), so the demo uses flash-lite.
- **Also:** `ntk eval answers --pace SECONDS` keeps within the free tier's per-minute limit; a 429 reports Gemini's retry delay; one model failing no longer drops the others' scores.
- **Next:** Chapter 4 is complete: merge it into `main` (with your OK), then Chapter 5.

## 2026-12-21 — Chapter 4: evals on the richer Acme text
- **Done:** removed the background agent's worktree, branch and Postgres container (its rewrites matched ours exactly), reloaded the local seed with the rewritten text (with your OK; local audit rows deleted again) and re-ran both evals.
- **Retrieval:** unchanged within noise. jina + MiniLM-L-6 is R@5 0.87 (was 0.87), MRR 0.80 (was 0.79); the same three questions miss. D-025/D-028 stand. Still 1,269 chunks: sections fit one chunk each, so the chunks just got longer.
- **Answers (granite4:3b):** 14 of 16 answerable (was 15), refusals and hidden-item safety still perfect, median 2.0 s. `leaked-secret` was already a retrieval miss; the model now answers from the runbook's Steps instead of its Mitigation section. `liability-bluefin` answers "2 times the annual fees" but cites Northwind's contract: Northwind's fuller rewrite outranks Bluefin's terse original. A real retrieval weakness for the eval work in Chapter 5.
- **Fixed on the way:** the rewrite prompt joined required strings with ` | ` and the model copied it into 5 rewrites ("set at 2 | 2x the annual fees"). The prompt now quotes them; the checks refuse a `|` or `"` the source lacks and any dropped identifier (SEC-208). 8 items redone, 4 now fall back. The Bluefin eval fact accepts "2 times" as well as "2x".
- **Next:** check the Groq client with your real key; then Chapter 4 is ready to merge (with your OK).

## 2026-12-19 — Chapter 4: richer Acme text from the local model
- **Done (background agent, in its own worktree):** `ntk rewrite` has granite4:3b rewrite each Acme document and ticket section by section into fuller prose, committed as data under `data/acme/rewrites/` with the hash of the generated source it came from (D-045). The generated items and their strict drift test are unchanged; a rewrite is seeded only while its source hash matches, and a test checks every committed rewrite without a model. 346 of 387 docs and tickets were rewritten, 41 fell back to their source (mostly a dropped or invented number); code was left alone. I replayed its 4 commits onto this branch; slugs, titles and access lists still come only from the manifest.
- **Checked:** lint, types and the full backend suite on the combined branch.
- **Not yet:** the retrieval and answer evals on the richer text (needs a re-seed of the local database).

## 2026-12-19 — Chapter 4: Groq client for the demo model
- **Done:** you chose Groq for the public demo's free hosted model (D-043) and moved the Vercel deploy to Chapter 9 (D-044). `groq:<model>` now works behind the model interface: strict JSON output, the key only in the Authorization header, and a 429 becomes a clear "rate limited" error (the API answers 503).
- **Checked:** tested against a stub server (request shape, streaming, errors never show the key); not yet against Groq itself.
- **You need to:** create a free Groq account (no card) at https://console.groq.com, make a key, run `infra/scripts/make-env.sh --add-missing`, put the key in `.env` as `GROQ_API_KEY`, then tell me so I can run `ntk eval answers --model groq:openai/gpt-oss-20b`. Also check your account's limits page: the docs' table (about 100 requests a day for gpt-oss) may be the paid plan's.

## 2026-12-19 — Chapter 4: Playwright end-to-end tests
- **Done:** `cd frontend && npm run e2e` runs 10 browser tests against real Postgres and Keycloak: sign-in/out, each of alice, bob, lucia and quinn asks about all 12 honeypots and sees only matrix-allowed sources and no hidden canary, "view as", and the explainer (Lucia answered; bob, alice, quinn refused). It starts its own API (`fake:cite-all`) on 8001 and web app on 3100 (added to the realm). Test users get throwaway passwords through Keycloak's admin API, held in memory and removed afterwards (D-042); expected answers come from the new `ntk acl matrix`.
- **Checked:** all 10 pass; after the run no persona has a password left in Keycloak.
- **Done for you:** reloaded the local seed and recreated Keycloak (with your OK), so both have `search-admins` and the e2e origin. Passwords you set by hand are gone: rerun `infra/scripts/set-user-password.sh <user>`.
- **Next:** a CI job for the e2e tests later (D-042); Chapter 4's remaining tasks are the Vercel deploy and the hosted demo model (both need your choices), and richer item text (a background agent is on it).

## 2026-12-19 — Chapter 4: "Why can X see Y?" admin page
- **Done:** `/admin/explain` in the web app shows whether a user can see a document, who it's shared with, and the membership chains behind it (D-041). Only the new Acme group `search-admins` (Lucia) gets answers; the database function `ntk_explain` (migration 0013) checks that with the admin's fresh token groups and audits every lookup. `POST /admin/explain` on the API; the chat header links to the page.
- **Checked:** the API's answers match the matrix for every persona × every honeypot; every other persona gets the same 403 for real and made-up documents; mutation checks (any group counts as admin; token groups not passed) fail the tests. Real sign-in as Lucia isn't scripted (no passwords in git), so I haven't clicked through the page. The reviewer agent found no leak; I fixed its findings (the refusal has its own error code `NTK01`, the function's owner must bypass RLS (a deploy requirement, now tested), a token claiming `search-admins` that the database doesn't list is tested, refused attempts are logged by username).
- **You need to run:** `cd backend && uv run ntk seed --replace` (reloads the local seed so the database has `search-admins`), `docker compose up -d --force-recreate keycloak` (re-imports the realm; passwords set with `set-user-password.sh` are lost), then `infra/scripts/set-user-password.sh lucia` to try the page. Migration 0013 is already applied locally.
- **Also:** test databases are now named per checkout, so parallel worktrees don't drop each other's; `fake:cite-all` (start the API with `LLM_PROVIDER=fake LLM_MODEL=cite-all`) is the first Playwright sub-task. The Playwright task is split in `PLAN.md` (D-042: throwaway Keycloak passwords, local first). A background agent is doing "richer Acme item text" in its own worktree.
- **Next:** Playwright setup.

## 2026-12-19 — Chapter 4: demo "view as"
- **Done:** a picker lets a signed-in visitor ask as a listed Acme persona (D-040, migration 0012). Off unless `NTK_DEMO_VIEW_AS` lists names; unlisted names get the same refusal as when it is off; the question is answered with exactly what that person would get (tested against their own token for each persona) and the audit log records who really asked.
- **Checked:** mutation checks on the allow-list and on the groups handling both fail the tests; my first version of the test missed the second one, so I made it compare against the persona's own answers.
- **You need to run:** `cd backend && uv run alembic upgrade head` (done locally), and add `NTK_DEMO_VIEW_AS=alice,bob` to `.env` if you want the picker locally (`infra/scripts/make-env.sh --add-missing` adds the empty name).

## 2026-12-19 — Chapter 4: freshness
- **Done:** a group dropped in Keycloak now takes effect on the person's next question (D-039, migration 0011). The API passes the token's groups into the database per transaction, and a group counts only if the database and the fresh token both list it. Grace with no groups on her token drops from 122 visible items to the 6 shared with her personally.
- **Tests:** a property test (random orgs, random listed groups) matches a plain reference and never widens; every persona and honeypot through the API with no groups, and with every group claimed; malformed claims and settings fail; mutation checks on the migration (let all groups through; ignore the list) both failed the tests.
- **You need to run:** `cd backend && uv run alembic upgrade head` (I already ran it on your local database).

## 2026-12-19 — Chapter 4: sign-in and the chat screen
- **Done:** the Next.js server signs people in through Keycloak (code flow + PKCE, D-037) and proxies questions to `/ask` with a fresh token per question (D-038); the chat streams answers and shows cited sources beside them, with `[S1]` markers linking only to sources the API cited. 72 frontend tests (sealed cookies, forged state, cross-site requests, no tokens in responses, API failures, stream parsing); a mutation check on the origin and state checks failed the tests as it should.
- **Checked for real:** the running app redirects to Keycloak, which accepts the request and shows its login form. A full sign-in needs a person: passwords are generated and never given to me.
- **Next:** freshness (group changes take effect next request), "view as" persona switch, "why can X see Y?", Playwright, Vercel, hosted model tier, richer item text.

## 2026-12-19 — Chapter 4: the app skeleton
- **Done:** `frontend/` holds a Next.js + TypeScript + Tailwind app with strict types, security headers, a stream reader for `/ask`'s events (`src/lib/sse.ts`, tested with chunked, CRLF and malformed input) and a `Frontend checks` CI job (D-036). Chapter 3 PR #4 was merged first.
- **Gotcha:** npm downloads were very slow and failed once on the network; `--fetch-retries` with long timeouts got through.
- **Next:** sign-in with Keycloak (sessions in HttpOnly cookies), then the chat calling `/ask` from the server.

## 2026-12-18 — Chapter 3: local model chosen, chapter done
- **Done:** ran `ntk eval answers` on granite4:3b (Apache-2.0): 94% answered with a relevant citation, 100% declined on unanswerable questions, hidden-document questions never leaked, valid JSON every time, median 4.1 s (D-035). Chosen as the local model; qwen3:4b and phi4-mini skipped.
- **Next:** open the Chapter 3 PR; the user sets `LLM_MODEL=granite4:3b` in `.env`. Then Chapter 4.

## 2026-12-18 — Chapter 3: tracing; Ollama installed
- **Done:** OpenTelemetry tracing (D-034), approved by the user: each answer is a trace of search, model and citation steps holding chunk ids, never text. Fixed two test type errors CI caught (local checks now run plain `uv run mypy`, as CI does).
- **Ollama:** installed with Homebrew (the formula) after a long download; runs on `127.0.0.1:11434` only. Pulling granite4:3b, qwen3:4b and phi4-mini.
- **Next:** check model licences, run `ntk eval answers`, record the choice; then the viewer (Phoenix or Langfuse) when the connection allows.

## 2026-12-18 — Chapter 3: `/ask`, the API's login role, sign-in
- **Done:** `POST /ask` streams a cited answer as server-sent events for the user named in a verified Keycloak token (D-032). The API reaches Postgres only as `ntk_api`, which can only act as `ntk_app` (D-031, migration 0009); `ntk_user_id()` maps usernames to ids (migration 0010). Keycloak tokens now carry the `needtoknow-api` audience (realm regenerated). `make-env.sh --add-missing` adds new names to an existing `.env`; `ntk db api-password` sets the login's password. Model settings now use `LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_BASE_URL` from `.env.example`.
- **Tests:** tokens that are missing, forged, expired, for another service, from another issuer, refresh tokens or without a username are refused before the model is asked; identity can't be passed in the body; signed-in strangers see nothing; hidden and missing documents get the same reply; for every persona and honeypot, the API cites only allowed items and never leaks an uncleared canary; each question is audited; no database login, no model setting or a failing model give a plain 503. Token fixtures moved to `tests/conftest.py`; fake replies to `tests/fakes.py`.
- **For the user to run once:** `infra/scripts/make-env.sh --add-missing`, then `cd backend && uv run alembic upgrade head && uv run ntk db api-password`.
- **Next:** choose the answer model once Ollama finishes installing; then tracing.

## 2026-12-18 — Chapter 3: answer test and audit log
- **Answer test:** `ntk eval answers --model ollama:<tag>` asks 25 questions as their personas through the real answer path (16 answerable with facts, 4 with no answer, 4 hidden from the asker); grades facts plus citations, refusals, JSON validity and time. Fake-model tests check the question set against the items and the matrix.
- **Audit log (D-030):** migration 0008; every answer, declined ones included, records the question, model, chunks shown and cited. The app may only append events for its own identity.
- **Ollama:** the user approved `brew install ollama` (formula, not the self-updating app). Candidates after checking the library: granite4:3b (IBM, Apache-2.0), qwen3:4b, phi4-mini (licences to confirm with `ollama show --license`). The install is still downloading over a slow connection.
- **Next:** run the answer test on the three models; then tracing and `/ask`.

## 2026-12-18 — Chapter 2 merged; Chapter 3 brought up to date
- **Merged:** the user merged PR #3 with a normal merge commit (`80cf486`); recorded as the convention (D-029).
- **Done:** merged `main` into `chapter-3-cited-answers` (a rebase would have needed a force-push), keeping both sides of the docs; answers now pass the reranker to search.
- **Next:** install Ollama (the user approved the Homebrew formula and small Qwen/Granite/Phi models) and choose the local answer model.

## 2026-12-18 — Chapter 3 started: model interface; cited answers
- **Started:** the user asked to begin Chapter 3 while Chapter 2's reranker evaluation runs. The branch `chapter-3-cited-answers` is stacked on `chapter-2-secure-search` (rebase onto `main` after the Chapter 2 merge; see Gotchas).
- **Done:** `ntk.llm.models` (D-026): Ollama over the standard library, and a fake model that records what it was shown. `ntk.answer` (D-027): prompt with untrusted, delimited sources; JSON replies; citation check with an RLS re-check; one fixed no-answer message.
- **Tests:** prompt delimiters can't be broken from source text or the question; invented, missing or hidden citations are dropped; unusable replies (bad JSON, `found: false`, no valid citation) all give the same message; for every persona and honeypot, the model is shown and cites only allowed items, and uncleared people's prompts never contain the canary; a hidden document and a missing one get identical replies. Mutation checks: removing the RLS re-check or the marker clean-up each fails a test.
- **Next:** install Ollama (needs the user's go-ahead) to choose the local model; meanwhile the audit log and `/ask`.

## 2026-12-18 — Chapter 2 complete: reranking
- **Evaluation:** four small cross-encoders after jina on the 30 questions. MiniLM-L-6 lifts MRR@10 from 0.72 to 0.79; L-12 is about the same at twice the cost; the jina rerankers made ranking worse. Kept MiniLM-L-6 (D-028).
- **Done:** `search(..., reranker=...)` re-scores the top 30 fused hits; `ntk search` and `ntk eval latency` use the configured reranker. A whole search now takes ~140 ms (from ~14 ms).
- **Tests:** the reranker only reorders already-fetched hits; the 1,000-case Hypothesis subset property runs with and without it.
- **Next:** the user reviews and merges the Chapter 2 pull request; Chapter 3 continues on its stacked branch.

## 2026-12-18 — Chapter 2: embeddings chosen; hybrid search
- **Evaluation:** five fastembed models on 30 Acme questions. Chose jina-embeddings-v2-small-en (D-025): best top-5 recall (0.87), fast, 124 MB, reads whole chunks; bge-base scored a little higher on MRR but is 12× slower and too big for a free host.
- **Done:** migration 0007 adds `chunk.embedding vector(512)` with an HNSW index; `ntk seed` embeds chunks (title + text); `search` runs keyword and vector candidates under the user's identity (iterative HNSW scans) and fuses them with RRF. `NTK_EMBEDDING_MODEL` picks the model (`fake` in tests). `ntk eval latency` now also times vector queries.
- **Measured (Acme, medians):** keyword 2.5 ms and vector 1.7 ms under RLS (vector uses the HNSW index); a whole search 14 ms, mostly embedding the query.
- **Tests:** honeypot chunk texts as queries for every persona; candidate queries checked directly before fusion (a mutation showed result-level tests can't see candidate leaks); results fill up from visible chunks only; the Hypothesis subset property now runs 1,000 cases. Chapter 2's "done when" holds.
- **Next:** reranking with a local cross-encoder, kept only if the retrieval test improves; then the Chapter 2 pull request.

## 2026-12-18 — Chapter 2: query plans under Row-Level Security; latency baseline
- **Found:** with `EXPLAIN ANALYZE`, a keyword search as bob took 115 ms under RLS against 0.4 ms without it: the policies called the recursive `ntk_current_principals()` once per row. Also, the full-text GIN index is never used under RLS (`@@` isn't leakproof).
- **Done:** migration 0006 makes every policy compute the principals once per query (worst case now ~3 ms); `ntk eval latency` times keyword search with and without RLS and whole searches for several users, and lists the scans each plan uses. Baseline on Acme: keyword 0.36 ms without RLS, 2.5 ms with it; whole search 4.6 ms (medians).
- **Decision D-024:** keep access lists only in `document_access`; copying them onto chunks gained nothing measurable.
- **Tests:** a catalog test fails if any policy calls the function bare (checked by reverting the migration); latency measurement and CLI tests.
- **Next:** the HNSW plan under RLS once embeddings land (with `hnsw.iterative_scan`), then this task's box can be ticked.

## 2026-12-18 — Chapter 2: `ntk search`
- **Done:** `ntk search --as USER [--limit N] QUERY` resolves the user as the admin, then switches the session to `ntk_app` so RLS applies, and prints each hit with its heading path, slug and line range. Vector results will join automatically once embeddings land. The `ntk` command fixture moved to `tests/conftest.py`.
- **Tests:** the PLAN example (bob doesn't get the hiring plan, grace does, first); for every persona, sensitive queries return only allowed items; a leaver gets "No results."; unknown users are errors.
- **Next:** evaluation results, then vector search.

## 2026-12-18 — Chapter 2: embedding evaluation set up; keyword search
- **Embeddings (in progress):** the user chose fastembed (D-022). Added after vetting; the install stalled on a uv lock shared with a `uv run` in the user's terminal, so I stopped my own install and let theirs finish. `ntk eval retrieval` scores five candidate models (bge-small, MiniLM-L6, arctic-embed-s, jina-v2-small, bge-base) against a fake baseline on 30 Acme questions; the run is downloading models over a slow connection.
- **Keyword search:** migration 0005 adds a weighted full-text index on chunks; `ntk.search.engine.search` runs as the app role only, with the user's identity, and fuses rankings (D-023).
- **Tests:** fake embedder, evaluation scoring, fusion; search refuses the admin; for every persona, honeypot titles, slugs and canaries return only allowed items; each canary is found by exactly the people cleared for it; odd queries (injection-looking, operators, unterminated quotes) are safe; Hypothesis: 200 random person/query cases stay within the matrix. 273 tests green.
- **Next:** read the evaluation results, choose the model, add the vector column and index, and fuse vector with keyword search.

## 2026-12-18 — Chapter 2: chunking with source positions
- **Started:** PR #2 squash-merged by the user (`8386e7e`); branch `chapter-2-secure-search` from `main`.
- **Done:** `ntk.ingest.chunking.chunk_text` and the `chunk` table (migration 0004) under the document's RLS rule; `ntk seed` writes 1,269 chunks for the 443 items.
- **Tests:** Hypothesis properties (exact slices, ordered, no overlap, everything non-blank covered, at most 1,200 characters, trimmed, correct lines, deterministic), checked with 5,000 examples once; headings, code, long paragraphs. Database: every chunk equals its slice of the document; per persona, chunks visible exactly for the matrix's items, even with no join; none without identity; canaries in chunks only for cleared people. New catalog test: every non-identity table forces RLS and the app role only has SELECT. 239 tests green.
- **Decision D-021:** chunk design.
- **Next:** local embeddings, chosen with a small retrieval test.

## 2026-12-18 — Chapter 1 complete; pull request opened
- **Decided with the user:** the Ollama item-text task moves to Chapter 3, where Ollama gets installed anyway; templated text is enough for Chapter 2.
- **Next:** the user reviews and merges the Chapter 1 pull request; then Chapter 2 (secure hybrid search) on a new branch.

## 2026-12-18 — Chapter 1: `ntk acl explain`
- **Done:** `ntk acl explain --as USER --doc SLUG` prints ALLOWED or DENIED, who the item is shared with, and the membership chains (or the reason it's denied); without `--doc` it lists the user's groups with chains. Unknown users and documents exit with code 2. Output ends with an admin-only notice, since it reveals access lists of hidden items. Formatting lives in `ntk.acl.report`.
- **Tests:** run as a real command against the seeded Acme database: every persona × honeypot matches the matrix's verdict and reason; the PLAN example prints exactly as expected; group listings match the matrix's chains; unknown user, group-as-user and unknown document are errors. 217 tests green.
- **Chapter 1 Done-when:** matrix passes for every persona ✓; a raw `SELECT *` as the app role returns only allowed rows ✓; `acl explain` shows each decision with its reason ✓; each persona gets from the mock HR system only the pay its rules allow ✓.
- **Next:** the optional Ollama task (richer item text) needs the user's go-ahead; otherwise open the Chapter 1 pull request.

## 2026-12-18 — Chapter 1: property and bypass tests
- **Done:** Hypothesis builds random small orgs (nesting and loops allowed) and checks that RLS, the resolver and a plain reference agree for every user, that no identity sees nothing, and that adding a membership never removes access. A deliberately broken reference was caught, so the test can fail. Bypass tests as the app role: `SELECT *` per persona equals the matrix; turning row security off is refused; column statistics reveal nothing; no creating functions or temp tables; no role memberships; a leaky function in WHERE sees only allowed rows. Migration `0003` revokes TEMP from PUBLIC (defence in depth). 187 tests green.
- **Next:** `ntk acl explain --as <user> --doc <slug>`.

## 2026-12-18 — Chapter 1: permission matrix
- **Done:** `ntk.acl.matrix`: 41 people × (443 items + 41 pay records) = 19,844 cells, each allowed or not with a reason, honeypot cells carrying their canary; `PERSONAS` names 13 people. Shared fixtures `matrix` and `acme` (a seeded second test database, loaded once per run).
- **Tests:** the matrix is complete and states the policy (spot cells, CEO-only notes, leaver sees nothing); RLS returns exactly the matrix's items for all 41 people; canaries readable exactly as cleared; `explain` gives each persona the matrix's answer and reason word for word for every item; the HR service matches the matrix for all 1,681 pay lookups and every listing. Suite went from 29 s to 10 s after seeding once. 165 tests green.
- **Decision D-020:** the matrix as the single table of truth.
- **Next:** the remaining tests task (Hypothesis checks for group cycles and inheritance; any forgotten-filter gaps), then `ntk acl explain`.

## 2026-12-18 — Chapter 1: permission resolver
- **Done:** `ntk.acl.resolver`: `principals_of(conn, user)` returns the user and every group, nested included, each with its shortest membership chain (cycle-safe by id); `explain(conn, user, slug)` returns allowed or not, the access list, and a readable reason such as `chen → platform (on the access list)`.
- **Tests:** for all 41 people the resolver matches the org file and the database's own `ntk_current_principals()`; every chain is a shortest path of real memberships; for every person and honeypot, `explain` agrees with what RLS actually returns; reasons, unshared documents, cycles, unknown users (including a group name) and unknown documents. 137 tests green.
- **Next:** `permission_matrix`: persona × item (documents, tickets, code, pay records) → allowed + reason.

## 2026-12-18 — Chapter 1: honeypot documents
- **Done:** 12 honeypots added to the generated items (443 now): restructuring plan, acquisition memo, security incident, breach notification draft, HR investigation, settlement offer, the CEO's private notes, embargoed promotions, a contractor offboarding plan, compensation committee minutes, an unfixed pentest finding, and a runway downside case. Each is shared with 1-9 people and carries a unique canary recorded in the manifest. Existing items didn't change.
- **Tests:** at least 10 honeypots, each audience at most 10 people; contractors, interns, leavers and junior staff see none; a canary copied into another item is reported; and in the database, for all 41 people, the canaries readable through RLS are exactly those they're cleared for. 128 tests green.
- **Decision D-019:** honeypots with canaries in the manifest.
- **Next:** permission resolver (user -> all principals, nested groups expanded) as a Python API, plus `acl explain` reasons.

## 2026-12-18 — Chapter 1: mock HR system
- **Done:** new package `mockhr`: a separate FastAPI service with `GET /pay` and `GET /pay/{employee}`. It reads its own directory from `org.toml`, computes pay (base, bonus target, benefits, CTC in EUR) inside the salary bands, checks the caller's Keycloak access token, and applies HR's rules. Keycloak's `needtoknow` client now adds audience `mock-hr` to access tokens. `grace` moved into `people-ops`. Added PyJWT[crypto] after vetting (PyJWT by its long-time author, cryptography by PyCA; pip-audit clean).
- **Tests:** 14 rule cases (self, HR, manager, skip-level, peer, manager's pay, recruiting, CEO, leaver, contractor, unknown), listings per persona, pay inside bands and stable, 24 refused-token cases (missing, garbage, expired, no expiry, wrong issuer, wrong audience, ID token, other key, HMAC, no username, bad signature), and a boundary test that `ntk` and `mockhr` never import each other. Checked live: Keycloak serves an RS256 key, the service answers and refuses a fake token. 120 tests green.
- **Decision D-018:** the mock HR design.
- **Next:** honeypot documents for the leak tests.

## 2026-12-18 — Chapter 1: Keycloak realm from the org file
- **Done:** `ntk generate` (renamed from `generate-items`) now also writes the Keycloak realm: hand-written settings moved to `infra/keycloak/realm-base.json`; `ntk.seed.realm` adds Acme's 22 groups as a tree and 41 users (direct groups as paths, `tess` disabled, no passwords). The org file now refuses a group nested under two parents. `check-services.sh` checks Keycloak has every person; after a recreate it has all 41, and `chen`'s groups match the org file.
- **Tests:** committed realm equals the generator's output; users and disabled accounts match the org; group paths imply exactly the org's memberships for every person; every group appears once; no credentials, secret still a placeholder. 77 tests green.
- **Decision D-017:** realm generated from the org file plus a base file; no passwords in git.
- **Next:** mock HR system (pay records, its own rules, checks the caller's Keycloak token).

## 2026-12-18 — Chapter 1: seed items
- **Done:** `ntk generate-items` writes 431 items (245 docs, 130 tickets, 56 code files) to `data/acme/` from templates: handbook, all-hands notes, runbooks, designs, postmortems, PRDs, account plans, salary bands, hiring plan, calibration notes, HR cases, budgets, legal memos, board updates, 1:1 notes, Jira-style tickets and code from seven repos. Each category decides its access list (e.g. salary bands: People ops + leadership; contractors only see some platform runbooks, tickets and the infra repo). `ntk seed` now loads items too and refuses items that don't match the org.
- **Tests:** committed fixtures equal the generator's output; manifest agrees with org and files; persona spot checks; 1:1 notes private to the pair; and a database test that every one of the 41 people sees, through RLS with an unfiltered query, exactly the items their access allows. 71 tests green.
- **Decision D-016:** manifest + one file per item, generated and committed.
- **Next:** Keycloak realm generated from `org.toml`.

## 2026-12-18 — Chapter 1: seed org
- **Plan:** split the seed task into org, items, and richer text from Ollama (Ollama isn't installed; that part waits and gets asked about first).
- **Done:** `data/acme/org.toml`: Acme Payments, 41 people, 21 groups plus the derived `people-managers`, with reporting lines. `ntk.seed.org` validates it and answers `groups_of`, `reports` and `direct_members`; `ntk.seed.load` writes it to the database. New `ntk` CLI (argparse) with `ntk seed [--replace]`. `pydantic` declared directly (it was already in the lockfile through FastAPI).
- **Tests:** persona group facts, derived managers, 12 parametrized ways an org file is refused, and a database test that the RLS resolver gives every person exactly the groups the org file says. 57 tests green.
- **Decision D-015:** one org file as the source for database, Keycloak and HR.
- **Next:** seed items: about 400 documents, tickets and code files with access lists.

## 2026-12-18 — Chapter 1: Row-Level Security
- **Done:** migration `0002` adds the role `ntk_app` (no login, no superuser, no `BYPASSRLS`, owns nothing), enables and forces RLS on `document` and `document_access`, and lets the role only `SELECT` those two tables. `ntk_current_principals()` turns the transaction's `ntk.user_id` into the user plus every group they're in, through nested groups; cycles terminate. `ntk.acl.identity.as_user(conn, user_id)` sets the identity per transaction with parameterized `set_config`.
- **Tests:** 17 new forgotten-filter tests (`tests/db/test_rls.py`, helpers in `tests/roles.py`): no identity sees nothing; direct, group and nested-group access; unfiltered `count(*)`; other people's access entries hidden; a group id or unknown id as identity sees nothing; malformed identity fails; identity ends with its block; group cycles; the app role can't read identity tables or write anything; role attributes and `FORCE` checked from the catalog. 34 tests green.
- **Decision D-014:** how the app role and identity work; a login role for the deployed app comes when the API first queries the database.
- **Next:** seed data for Acme.

## 2026-12-18 — Chapter 1: schema
- **Done:** migration `0001` creates `principal` (users and groups), `app_user`, `app_group`, `group_member` (nested groups), `document` and `document_access`. Constraints keep the data well-formed regardless of the writer: user and group rows must point at the right kind of principal, only groups have members, no group contains itself, names and slugs are lowercase-dash, access entries cascade with their document. Settings (`ntk.config`) keep the password secret.
- **Tests:** shared fixtures (throwaway migrated database, per-test rollback) and builders (`make_user`, `make_group`, `add_member`, `make_doc`, `grant`); 13 schema tests including a migration upgrade/downgrade round trip. CI now has a Postgres service; 17 tests green there.
- **Decision D-013:** psycopg + plain parameterized SQL, Alembic migrations in SQL, no ORM.
- **Next:** Row-Level Security: an app role that can't bypass it, identity via `SET LOCAL`, no identity means no rows.

## 2026-12-18 — Chapter 0 merged; Chapter 1 started
- **Merged:** PR #1 (`chapter-0-foundations` → `main`, merge commit `676353d`) by the user; CI green on `main`. The user also switched the Render Blueprint to `main`; the live API now deploys from `main`.
- **Started:** branch `chapter-1-acme-permissions`; `render.yaml` now names `main` too (it changes on `main` only when this chapter merges, so Render won't switch back in between).
- **Next:** Chapter 1, first task: the schema.

## 2026-12-18 — API deployed on Render; Chapter 0 complete
- **Done:** the user created a free Render account (signed in with GitHub, access limited to this repo) and applied `render.yaml` as a Blueprint. https://needtoknow-api.onrender.com/health returns `{"status":"ok","version":"0.1.0"}`.
- **Chapter 0 Done-when:** CI green ✓; `/health` on a public URL ✓; a fake secret is blocked locally (pre-commit gitleaks) and in CI (planted-token self-test) ✓.
- **Next:** pull request `chapter-0-foundations` → `main` (the user approves the merge). After merging, point the Render Blueprint at `main` and update `branch:` in `render.yaml`. Then Chapter 1 on a new branch.

## 2026-12-18 — Deploy prepared; safe packages only
- **Deploy prep:** `backend/Dockerfile` (uv 0.11.7 + Python 3.12.13 slim, locked install without dev packages, runs as an unprivileged user, honours `$PORT`) and `render.yaml` (free web service, deploys the chapter branch only after CI passes, health check `/health`). Image tested locally: `/health` answers. Hugging Face Spaces was ruled out: Docker Spaces now need a paid plan.
- **The user asked for safe packages only (D-012):** checked `httpx2` is the genuine successor of `httpx`; pinned all four images by digest; CI now runs `pip-audit` (no known vulnerabilities); `CLAUDE.md` rule 4 and the reviewer now require vetting and pinning. The user also asked whether the repos involved were theirs: only `ananyap18/Need-To-Know`; the image registries are public downloads.
- **Waiting on the user:** a Render account (free, sign in with GitHub) to create the service from the blueprint.
- **Next:** deploy, then check `/health` on the public URL.

## 2026-12-18 — CI on GitHub Actions
- **Done:** `.github/workflows/ci.yml` runs on every push: backend lint, format, types, tests and the Claude Code hook tests; then gitleaks (checksum-verified download) self-tests on a planted fake token in a throwaway repo and scans the full history. First run green in 22 s: canary caught, 23 commits clean. Actions are pinned by commit hash.
- **Cost check:** GitHub Free includes about $12/month of Actions compute for private repos (~2,000 Linux minutes); with no payment method on file, usage is blocked at the limit, never billed. The user asked whether it was free; it is.
- **GitHub CLI:** installed with Homebrew; the user signed it in (`env -u GH_TOKEN gh auth login`, because their terminal sets `GH_TOKEN`), keeping Git's own credentials as they were.
- **Chapter 0 Done-when:** CI green ✓, fake secret blocked locally ✓ and in CI ✓; `/health` on a public URL is left (deploy task).
- **Next:** zero-cost hello-world deploy of the API (verify the free tier first).

## 2026-12-18 — FastAPI app with /health
- **Done:** `ntk.api.app` builds the app with a `create_app()` factory; `GET /health` returns `{"status": "ok", "version": ...}` and checks liveness only (no database, no model, no data). A shared `client` fixture in `tests/conftest.py` gives each test a fresh app. Verified on a live uvicorn server too.
- **Also:** tests now fail on any warning (`filterwarnings = ["error"]`); swapped `httpx` for `httpx2`, which Starlette's test client now expects.
- **Next:** private GitHub repo + CI (repo exists; CI is the remaining part): lint, type-check, tests, gitleaks over full history.

## 2026-12-18 — Local services: Postgres + pgvector and Keycloak
- **Done:** `compose.yaml` runs Postgres 16 with pgvector 1.0.0 and Keycloak 26.8.3 (dev mode), both published on 127.0.0.1 only. Keycloak imports the Acme realm from `infra/keycloak/realms/` with the `needtoknow` client (5-minute tokens, `groups` claim); its secret is a placeholder filled from `.env`. `infra/scripts/make-env.sh` creates `.env` with generated passwords; `infra/scripts/check-services.sh` checks health, ports, pgvector, the realm, the issuer, the admin login and the client secret without printing secrets. All checks pass.
- **Fixed on the way:** the token issuer followed whichever hostname was used (`127.0.0.1` vs `localhost`); `KC_HOSTNAME` now pins it.
- **Blocked once:** Claude's attempt to run `make-env.sh` was refused by the automated permission check (it writes credentials); the user ran it.
- **Next:** FastAPI app with `/health` and its first test.

## 2026-12-18 — Plan updated: pay is looked up live in a mock HR system
- **Question from the user:** if pay lives in Workday, does an employee get their own CTC but not their manager's?
- **Decision (D-011):** personal records in a system with its own permissions are looked up live with the user's own sign-in, never indexed. The source system enforces its rules, so NeedToKnow has nothing to mirror, no admin credential and no stored salaries. Indexing stays for searchable content.
- **Plan:** Chapter 1 adds a mock HR service (own pay, HR sees all, managers see direct reports') and pay records in the permission matrix; Chapter 5 adds the `get_compensation` tool (denied looks like not found, never cached, audited without figures); Chapter 6 adds pay attacks; Chapter 9 deploys the mock too.
- **Also:** put the decisions table back in order (D-010 had landed above D-009).
- **Next:** Chapter 0: Docker Compose.

## 2026-12-18 — Branch per chapter, GitHub remote, agentic harness
- **GitHub:** repo `ananyap18/Need-To-Know` created by the user; it started public, so it was made private before the first push (D-007). `main` and `chapter-0-foundations` are pushed.
- **Branches:** one branch per chapter, merged into `main` by pull request when the chapter is done (D-010). A pre-commit hook blocks direct commits to `main`.
- **Harness (`.claude/`):** `settings.json` allows routine checks and read-only git, asks before push, merge and destructive commands, and denies reading `.env` and key files. A guard hook blocks `--no-verify`, `git commit -n`, `SKIP=`, force-pushes and hook-path changes (23 tests, run by pre-commit). A Ruff hook fixes and formats each Python file Claude edits. Commands `/next` and `/chapter-summary`; a read-only `reviewer` subagent that checks leaks, RLS, secrets and test reuse.
- **Lesson:** pre-commit's Ruff rewrote the guard to Python 3.10+ syntax; on the system Python 3.9 it crashed and, since it fails closed, blocked every shell command. Fixed with a py39 Ruff config for `.claude/hooks/` and the hook tests above.
- **Next:** Docker Compose: Postgres 16 + pgvector, and Keycloak with the Acme realm as code.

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
