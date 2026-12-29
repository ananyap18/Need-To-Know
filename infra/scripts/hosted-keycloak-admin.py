#!/usr/bin/env python3
"""Give the hosted Keycloak a permanent admin, then delete the temporary bootstrap `admin`.

    python3 infra/scripts/hosted-keycloak-admin.py                     # create the permanent admin
    python3 infra/scripts/hosted-keycloak-admin.py --remove-bootstrap  # ...and delete `admin`

- The permanent admin is `HOSTED_KC_ADMIN_USERNAME` (default `ntk-admin`) in the master realm,
  with the master realm's `admin` role. Its password is `HOSTED_KC_ADMIN_PASSWORD` from `.env`;
  if that is empty or missing, a new one is generated and written to `.env`.
- Signs in as the bootstrap admin (`HOSTED_KC_BOOTSTRAP_ADMIN_PASSWORD`) while it exists, else
  as the permanent admin. Safe to run again.
- Standard library only. Passwords and tokens never reach a command line, a log or the output.
- `NTK_ENV_FILE` points at another `.env` (default: the repo root's).
"""

import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = Path(os.environ.get("NTK_ENV_FILE") or ROOT / ".env")
BOOTSTRAP_USER = "admin"


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text().splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() and not name.lstrip().startswith("#"):
            values[name.strip()] = value.strip().strip("'\"")
    return values


def ensure_password(env: dict[str, str]) -> str:
    if env.get("HOSTED_KC_ADMIN_PASSWORD"):
        return env["HOSTED_KC_ADMIN_PASSWORD"]
    password = secrets.token_hex(24)
    text = ENV_FILE.read_text()
    lines = [
        ln for ln in text.splitlines() if not ln.startswith("HOSTED_KC_ADMIN_PASSWORD=")
    ]
    lines.append(f"HOSTED_KC_ADMIN_PASSWORD={password}")
    ENV_FILE.write_text("\n".join(lines) + "\n")
    os.chmod(ENV_FILE, 0o600)
    print(f"Generated HOSTED_KC_ADMIN_PASSWORD in {ENV_FILE.name} (not shown).")
    return password


class Admin:
    def __init__(self, base: str, username: str, password: str) -> None:
        self.base = base
        body = urllib.parse.urlencode(
            {
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": username,
                "password": password,
            }
        ).encode()
        url = f"{base}/realms/master/protocol/openid-connect/token"
        with urllib.request.urlopen(
            urllib.request.Request(url, data=body), timeout=300
        ) as r:
            self.token = json.load(r)["access_token"]

    def call(self, method: str, path: str, data: object = None) -> object:
        req = urllib.request.Request(
            f"{self.base}/admin/realms{path}",
            method=method,
            data=None if data is None else json.dumps(data).encode(),
            headers={
                "authorization": f"Bearer {self.token}",
                "content-type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"Keycloak admin {method} {path.split('?')[0]} failed ({e.code})")
        return json.loads(raw) if raw else None

    def user(self, username: str) -> dict | None:
        query = urllib.parse.urlencode({"username": username, "exact": "true"})
        users = self.call("GET", f"/master/users?{query}")
        assert isinstance(users, list)
        return users[0] if users else None


def try_sign_in(base: str, username: str, password: str) -> Admin | None:
    if not password:
        return None
    try:
        return Admin(base, username, password)
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            return None
        raise


def main() -> None:
    remove_bootstrap = "--remove-bootstrap" in sys.argv[1:]
    env = read_env()
    base = (
        env.get("HOSTED_KEYCLOAK_URL") or "https://needtoknow-keycloak.onrender.com"
    ).rstrip("/")
    username = env.get("HOSTED_KC_ADMIN_USERNAME") or "ntk-admin"
    password = ensure_password(env)

    admin = try_sign_in(
        base, BOOTSTRAP_USER, env.get("HOSTED_KC_BOOTSTRAP_ADMIN_PASSWORD", "")
    )
    signed_in_as = BOOTSTRAP_USER
    if admin is None:
        admin = try_sign_in(base, username, password)
        signed_in_as = username
    if admin is None:
        sys.exit("Neither the bootstrap admin nor the permanent admin could sign in.")
    print(f"Signed in to {base} as {signed_in_as}.")

    if admin.user(username) is None:
        admin.call("POST", "/master/users", {"username": username, "enabled": True})
        print(f"Created {username} in the master realm.")
    user = admin.user(username)
    assert user is not None
    admin.call(
        "PUT",
        f"/master/users/{user['id']}/reset-password",
        {"type": "password", "value": password, "temporary": False},
    )
    role = admin.call("GET", "/master/roles/admin")
    admin.call("POST", f"/master/users/{user['id']}/role-mappings/realm", [role])
    print(f"{username} has the master realm's admin role and the password from .env.")

    permanent = Admin(base, username, password)  # proves the new login works on its own
    acme = permanent.call("GET", "/acme/users/count")
    print(f"Checked: {username} signs in and sees {acme} users in acme.")

    bootstrap = permanent.user(BOOTSTRAP_USER)
    if bootstrap is None:
        print(f"The bootstrap {BOOTSTRAP_USER} is already gone.")
    elif remove_bootstrap:
        permanent.call("DELETE", f"/master/users/{bootstrap['id']}")
        gone = permanent.user(BOOTSTRAP_USER) is None
        print(
            f"Deleted the bootstrap {BOOTSTRAP_USER}: {'confirmed' if gone else 'STILL THERE'}."
        )
    else:
        print(
            f"The bootstrap {BOOTSTRAP_USER} still exists; run again with --remove-bootstrap."
        )


if __name__ == "__main__":
    main()
