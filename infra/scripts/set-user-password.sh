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
export NTK_NEW_PASSWORD

# `-e NAME` without a value passes it from this shell, so it never appears in a command line.
docker compose exec -T -e NTK_NEW_PASSWORD -e NTK_USER="$user" keycloak bash -c '
  set -euo pipefail
  kcadm=/opt/keycloak/bin/kcadm.sh
  config=/tmp/ntk-pw-$$.config
  trap "rm -f $config" EXIT
  $kcadm config credentials --config "$config" --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1 ||
    { echo "The Keycloak admin login from .env was refused." >&2; exit 1; }
  $kcadm set-password --config "$config" -r acme --username "$NTK_USER" \
    --new-password "$NTK_NEW_PASSWORD" >/dev/null 2>&1 ||
    { echo "Could not set the password (is \"$NTK_USER\" an Acme user?)." >&2; exit 1; }
'
echo "Password set for $user. Sign in at http://localhost:3000 as $user."
