# Start and stop NeedToKnow locally

Run everything from the repo root unless a step says otherwise. Open one terminal tab per
long-running step (the ones marked **keeps running**).

## Start

1. **Database and Keycloak** (Docker Desktop must be open)
   ```
   docker compose up -d db keycloak
   infra/scripts/check-services.sh      # optional: confirms both are healthy
   ```
2. **Ollama**, the local model server (**keeps running**; stays on this machine only)
   ```
   OLLAMA_HOST=127.0.0.1:11434 ollama serve
   ```
3. **API** (**keeps running**)
   ```
   cd backend && uv run uvicorn ntk.api.app:app --port 8000
   ```
4. **Web app** (**keeps running**)
   ```
   cd frontend && npm run dev
   ```
5. Open <http://localhost:3000> and sign in.

If the database was just created or you pulled new code, run this once before step 3:
```
cd backend && uv run alembic upgrade head
```

## Sign in

Acme users have no passwords in git. Give the person you want to sign in as a password on
your machine (it asks twice and never shows it):
```
infra/scripts/set-user-password.sh bob
```
Then sign in at <http://localhost:3000> as `bob` with that password.

## Stop

Stop in the reverse order.

1. **Web app, API, Ollama:** press `Ctrl+C` in each terminal tab.
2. **Database and Keycloak** (keeps your data):
   ```
   docker compose stop
   ```
3. **Check nothing is left** (each should print nothing):
   ```
   lsof -ti tcp:3000 -sTCP:LISTEN
   lsof -ti tcp:8000 -sTCP:LISTEN
   lsof -ti tcp:11434 -sTCP:LISTEN
   docker ps --format '{{.Names}}'
   ```
   If a port is still held, stop only that program: `kill <the number it printed>`.

Never use `docker compose down -v`: it deletes the database and Keycloak data.

## Settings that matter in `.env`

`.env` is never committed and is created by `infra/scripts/make-env.sh`.

| Name | Why |
|---|---|
| `LLM_MODEL=granite4:3b` | The local answer model; without it questions get "unavailable". |
| `NTK_DEMO_VIEW_AS=alice,bob` | Optional. Shows the "view as" picker. Leave empty outside the demo. |

After adding new names to `.env.example`, run `infra/scripts/make-env.sh --add-missing`.

## Ports

| Port | What |
|---|---|
| 3000 | Web app |
| 8000 | API |
| 8080 | Keycloak |
| 5432 | Postgres |
| 11434 | Ollama |

## If something fails

- **"Sign-in isn't set up on this server":** a name is missing in `.env`; the web app's
  terminal says which one (names only, never values).
- **"Something went wrong" after asking:** check the API and Ollama tabs are running and
  `LLM_MODEL` is set.
- **Sign-in page says the password is wrong:** run `set-user-password.sh` again for that user.
