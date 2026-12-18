#!/usr/bin/env bash
# Smoke-check the local services started with `docker compose up -d db keycloak`.
#
# Never prints a secret: commands that need a password run inside the containers, which
# already hold them, and only report pass or fail. Never add `set -x` here.
set -euo pipefail

cd "$(dirname "$0")/../.."

fail() {
  echo "FAIL: $*" >&2
  exit 1
}
pass() { echo "ok    $*"; }

# 1. Both containers are up and report healthy (wait up to ~3 minutes on a first start).
for service in db keycloak; do
  for _ in $(seq 1 90); do
    id=$(docker compose ps -q "$service")
    [[ -n $id ]] || fail "$service is not running: docker compose up -d db keycloak"
    health=$(docker inspect --format '{{.State.Health.Status}}' "$id")
    [[ $health == healthy ]] && break
    sleep 2
  done
  [[ $health == healthy ]] || fail "$service is $health (see: docker compose logs $service)"
  pass "$service is healthy"
done

# 2. Ports are published on this machine only.
for target in "db 5432" "keycloak 8080"; do
  read -r service port <<<"$target"
  address=$(docker compose port "$service" "$port")
  [[ $address == 127.0.0.1:* ]] || fail "$service is published on $address, not 127.0.0.1"
  pass "$service listens on $address only"
done

# 3. Postgres 16 with pgvector, and vector search works.
result=$(docker compose exec -T db sh -c 'psql -qtA -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT current_setting('server_version_num')::int / 10000
       || ' ' || (SELECT extversion FROM pg_extension WHERE extname = 'vector')
       || ' ' || ('[1,2,3]'::vector <-> '[1,2,5]'::vector);
SQL
)
read -r major vector_version distance <<<"$result"
[[ $major == 16 ]] || fail "expected Postgres 16, got $major"
[[ -n $vector_version ]] || fail "pgvector extension is not installed"
[[ $distance == 2 ]] || fail "vector distance check returned $distance, expected 2"
pass "Postgres $major with pgvector $vector_version answers vector queries"

# 4. The Acme realm is served over OIDC.
keycloak=$(docker compose port keycloak 8080)
issuer=$(curl -sf "http://$keycloak/realms/acme/.well-known/openid-configuration" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["issuer"])') ||
  fail "realm acme is not served at http://$keycloak/realms/acme"
[[ $issuer == "http://localhost:${keycloak##*:}/realms/acme" ]] ||
  fail "issuer is $issuer; tokens must always name http://localhost (KC_HOSTNAME)"
pass "realm acme is served with a fixed issuer ($issuer)"

# 5. The admin account from .env works, the client secret in Keycloak is the one from .env
#    (proof the realm file's placeholder was filled in at import), and every Acme person is a user.
# Bash built-ins only: the Keycloak image is minimal (no curl; grep and mktemp not assumed).
expected_users=$(grep -c '^\[\[people\]\]' data/acme/org.toml)
docker compose exec -T -e NTK_EXPECTED_USERS="$expected_users" keycloak bash -c '
  set -euo pipefail
  kcadm=/opt/keycloak/bin/kcadm.sh
  config=/tmp/ntk-check-$$.config
  trap "rm -f $config" EXIT
  $kcadm config credentials --config "$config" --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1 ||
    { echo "FAIL: the admin login from .env was refused" >&2; exit 1; }
  stored=$($kcadm get clients --config "$config" -r acme -q clientId=needtoknow --fields secret)
  if [[ $stored == *"\"$KEYCLOAK_CLIENT_SECRET\""* ]]; then
    echo "ok    admin login works; client secret matches .env (value not shown)"
  elif [[ $stored == *"\${"* ]]; then
    echo "FAIL: the realm placeholder was stored as text, not filled in" >&2; exit 1
  else
    echo "FAIL: the client secret in Keycloak does not match .env" >&2; exit 1
  fi
  users=$($kcadm get users/count --config "$config" -r acme)
  [[ $users == "$NTK_EXPECTED_USERS" ]] ||
    { echo "FAIL: realm acme has $users users, org.toml has $NTK_EXPECTED_USERS (run: docker compose up -d --force-recreate keycloak)" >&2; exit 1; }
  echo "ok    realm acme has all $users people from data/acme/org.toml"
'

echo "All local services are ready."
