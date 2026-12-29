#!/usr/bin/env bash
# Create .env from .env.example, with freshly generated passwords for the local services.
#
#   infra/scripts/make-env.sh                # create .env (refuses if it exists)
#   infra/scripts/make-env.sh --add-missing  # append names .env.example has and .env lacks
#
# - Never prints a secret.
# - Never changes or removes a line already in .env: to start over, delete it yourself first
#   (and run `docker compose down -v`, since Postgres keeps the password it started with).
# - Values that must come from elsewhere (GitHub OAuth app, DATABASE_URL, ...) stay empty.
set -euo pipefail

cd "$(dirname "$0")/../.."

# One line of .env for a line of .env.example: generated secrets and local defaults filled in.
env_line() {
  local line=$1 name
  if [[ $line =~ ^([A-Z_][A-Z0-9_]*)= ]]; then
    name=${BASH_REMATCH[1]}
    case $name in
      POSTGRES_PASSWORD | KC_BOOTSTRAP_ADMIN_PASSWORD | KEYCLOAK_CLIENT_SECRET | NTK_API_DB_PASSWORD | \
        HOSTED_KEYCLOAK_DB_PASSWORD | HOSTED_KC_BOOTSTRAP_ADMIN_PASSWORD | HOSTED_KEYCLOAK_CLIENT_SECRET | HOSTED_KC_ADMIN_PASSWORD | \
        NTK_HOSTED_API_DB_PASSWORD)
        line="$name=$(openssl rand -hex 24)"
        ;;
      SESSION_SECRET | NTK_HISTORY_KEY | HOSTED_SESSION_SECRET)
        line="$name=$(openssl rand -hex 32)"
        ;;
      POSTGRES_USER)
        if [[ $line == "$name=" ]]; then line="$name=ntk_admin"; fi
        ;;
      POSTGRES_DB)
        if [[ $line == "$name=" ]]; then line="$name=needtoknow"; fi
        ;;
      KC_BOOTSTRAP_ADMIN_USERNAME)
        if [[ $line == "$name=" ]]; then line="$name=admin"; fi
        ;;
    esac
  fi
  printf '%s\n' "$line"
}

umask 077 # .env readable by you only

if [[ ${1:-} == "--add-missing" ]]; then
  [[ -e .env ]] || { echo "No .env yet; run without --add-missing first." >&2; exit 1; }
  added=()
  while IFS= read -r line || [[ -n $line ]]; do
    if [[ $line =~ ^([A-Z_][A-Z0-9_]*)= ]]; then
      name=${BASH_REMATCH[1]}
      if ! grep -q "^${name}=" .env; then
        env_line "$line" >>.env
        added+=("$name")
      fi
    fi
  done <.env.example
  if ((${#added[@]})); then
    echo "Added to .env (values not shown): ${added[*]}"
  else
    echo ".env already has every name in .env.example."
  fi
  exit 0
fi

if [[ -e .env ]]; then
  echo ".env already exists; leaving it untouched. To add new names, use --add-missing." >&2
  exit 1
fi

while IFS= read -r line || [[ -n $line ]]; do
  env_line "$line"
done <.env.example >.env

echo "Created .env with generated local passwords (values not shown)."
