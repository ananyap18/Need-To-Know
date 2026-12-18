#!/usr/bin/env bash
# Create .env from .env.example, with freshly generated passwords for the local services.
#
# - Never prints a secret.
# - Never touches an existing .env: to start over, delete it yourself first
#   (and run `docker compose down -v`, since Postgres keeps the password it started with).
# - Values that must come from elsewhere (GitHub OAuth app, DATABASE_URL, ...) stay empty.
set -euo pipefail

cd "$(dirname "$0")/../.."

if [[ -e .env ]]; then
  echo ".env already exists; leaving it untouched." >&2
  exit 1
fi

umask 077 # .env readable by you only
while IFS= read -r line || [[ -n $line ]]; do
  if [[ $line =~ ^([A-Z_][A-Z0-9_]*)= ]]; then
    name=${BASH_REMATCH[1]}
    case $name in
      POSTGRES_PASSWORD | KC_BOOTSTRAP_ADMIN_PASSWORD | KEYCLOAK_CLIENT_SECRET)
        line="$name=$(openssl rand -hex 24)"
        ;;
      SESSION_SECRET)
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
done <.env.example >.env

echo "Created .env with generated local passwords (values not shown)."
