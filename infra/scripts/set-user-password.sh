#!/usr/bin/env bash
# Give one Acme user a password in the LOCAL Keycloak, so you can sign in to the web app.
#
#   infra/scripts/set-user-password.sh bob
#
# - Asks for the password with no echo; nothing is printed, logged or written to a file.
# - Acme users have no passwords in the realm file on purpose (no secrets in git), so this is
#   done per machine, only for the people you want to sign in as.
# - The password is permanent (not "temporary") and lives only in your local Keycloak database.
set -euo pipefail

cd "$(dirname "$0")/../.."

user=${1:-}
[[ $user =~ ^[a-z][a-z0-9._-]*$ ]] || { echo "Usage: $0 <acme username, e.g. bob>" >&2; exit 2; }

read -r -s -p "New password for $user (not shown): " NTK_NEW_PASSWORD
echo
read -r -s -p "Again: " again
echo
[[ -n $NTK_NEW_PASSWORD && $NTK_NEW_PASSWORD == "$again" ]] || { echo "Passwords differ or are empty." >&2; exit 1; }

[[ ! $NTK_NEW_PASSWORD =~ [[:cntrl:]] ]] || { echo "No control characters, please." >&2; exit 1; }
export NTK_NEW_PASSWORD

# No password ever appears in a command line (which `ps` would show, on the host too):
# - `-e NAME` without a value passes it from this shell's environment;
# - kcadm reads the admin password from KC_CLI_PASSWORD, and the new one as JSON on stdin
#   (`printf` is a shell builtin, so it runs no program with the password as an argument).
docker compose exec -T -e NTK_NEW_PASSWORD -e NTK_USER="$user" keycloak bash -c '
  set -euo pipefail
  # --no-config: each call signs in on its own, so no admin token is written to a file.
  export KC_CLI_PASSWORD=$KC_BOOTSTRAP_ADMIN_PASSWORD
  kcadm() {
    /opt/keycloak/bin/kcadm.sh "$@" --no-config --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME"
  }
  id=$(kcadm get users --target-realm acme -q username="$NTK_USER" -q exact=true --fields id \
    --format csv --noquotes 2>/dev/null) ||
    { echo "The Keycloak admin login from .env was refused." >&2; exit 1; }
  [[ $id =~ ^[0-9a-f-]+$ ]] || { echo "\"$NTK_USER\" is not an Acme user." >&2; exit 1; }
  value=${NTK_NEW_PASSWORD//\\/\\\\}
  value=${value//\"/\\\"}
  printf "{\"type\":\"password\",\"temporary\":false,\"value\":\"%s\"}" "$value" |
    kcadm update "users/$id/reset-password" --target-realm acme -f - >/dev/null 2>&1 ||
    { echo "Could not set the password for \"$NTK_USER\"." >&2; exit 1; }
'
echo "Password set for $user. Sign in at http://localhost:3000 as $user."
