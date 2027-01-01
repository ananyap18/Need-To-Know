#!/usr/bin/env python3
"""Open the hosted demo to visitors: shared Acme accounts with a published password (D-070).

    python3 infra/scripts/hosted-demo-accounts.py          # lock the realm down, set the passwords
    python3 infra/scripts/hosted-demo-accounts.py --check  # only report the current state

The password below is public on purpose: it is printed on the landing page and in the README.
It opens fake Acme accounts only. Because anyone may sign in as these people, the realm is
locked so that nobody signed in as them can take the account over:

- the account console is switched off, and the realm's default roles lose `manage-account`,
  so a visitor can't change the password, the name or the email, or add a second factor;
- the actions an app could start at sign-in (`kc_action`: update password, set up OTP or
  passkeys, delete a credential, update the profile, link an identity provider) are disabled;
- brute-force lockout is off: with the password public it protects nothing, and 30 wrong
  guesses would otherwise lock every visitor out of the demo account.

Run it again after the hosted realm is re-imported. Safe to run again. Signs in as the hosted
admin (`HOSTED_KC_ADMIN_USERNAME`, `HOSTED_KC_ADMIN_PASSWORD` from `.env`; `NTK_ENV_FILE`
points at another `.env`), and never prints the admin password or a token.
"""

import importlib.util
import sys
from pathlib import Path

DEMO_USERS = ("bob", "alice")
DEMO_PASSWORD = "acme-demo"  # public on purpose (D-070), not a secret  # gitleaks:allow
BLOCKED_ACTIONS = (
    "UPDATE_PASSWORD",
    "CONFIGURE_TOTP",
    "webauthn-register",
    "webauthn-register-passwordless",
    "CONFIGURE_RECOVERY_AUTHN_CODES",
    "delete_credential",
    "UPDATE_PROFILE",
    "idp_link",
)
REALM = "/acme"

_spec = importlib.util.spec_from_file_location(
    "hosted_admin", Path(__file__).with_name("hosted-keycloak-admin.py")
)
assert _spec and _spec.loader
kc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kc)


def account_role(admin: "kc.Admin") -> tuple[str, dict]:
    clients = admin.call("GET", f"{REALM}/clients?clientId=account")
    assert isinstance(clients, list) and clients
    role = admin.call("GET", f"{REALM}/clients/{clients[0]['id']}/roles/manage-account")
    assert isinstance(role, dict)
    return clients[0]["id"], role


def report(admin: "kc.Admin") -> bool:
    realm = admin.call("GET", REALM)
    assert isinstance(realm, dict)
    default = realm["defaultRole"]["name"]
    composites = admin.call("GET", f"{REALM}/roles/{default}/composites")
    assert isinstance(composites, list)
    console = admin.call("GET", f"{REALM}/clients?clientId=account-console")
    assert isinstance(console, list)
    actions = admin.call("GET", f"{REALM}/authentication/required-actions")
    assert isinstance(actions, list)
    open_actions = [
        a["alias"] for a in actions if a["enabled"] and a["alias"] in BLOCKED_ACTIONS
    ]
    checks = {
        "default roles without manage-account": all(
            c["name"] != "manage-account" for c in composites
        ),
        "account console off": not console or not console[0]["enabled"],
        "account-changing sign-in actions off": not open_actions,
        "brute-force lockout off": not realm["bruteForceProtected"],
        "registration and password reset off": not realm["registrationAllowed"]
        and not realm["resetPasswordAllowed"],
    }
    account_id, _ = account_role(admin)
    for username in DEMO_USERS:
        user = demo_user(admin, username)
        direct = admin.call(
            "GET", f"{REALM}/users/{user['id']}/role-mappings/clients/{account_id}"
        )
        assert isinstance(direct, list)
        creds = admin.call("GET", f"{REALM}/users/{user['id']}/credentials")
        assert isinstance(creds, list)
        kinds = sorted(c["type"] for c in creds)
        checks[
            f"{username}: only a password, no required actions, no manage-account"
        ] = (
            kinds == ["password"]
            and not user.get("requiredActions")
            and all(r["name"] != "manage-account" for r in direct)
        )
    for name, ok in checks.items():
        print(f"{'ok  ' if ok else 'OPEN'} {name}")
    return all(checks.values())


def demo_user(admin: "kc.Admin", username: str) -> dict:
    users = admin.call("GET", f"{REALM}/users?username={username}&exact=true")
    assert isinstance(users, list)
    if not users:
        sys.exit(f"No user {username} in the acme realm.")
    return users[0]


def lock_down(admin: "kc.Admin") -> None:
    realm = admin.call("GET", REALM)
    assert isinstance(realm, dict)
    admin.call(
        "PUT",
        REALM,
        {
            "bruteForceProtected": False,
            "registrationAllowed": False,
            "resetPasswordAllowed": False,
            "editUsernameAllowed": False,
        },
    )
    account_id, manage = account_role(admin)
    default = realm["defaultRole"]["name"]
    admin.call("DELETE", f"{REALM}/roles/{default}/composites", [manage])
    console = admin.call("GET", f"{REALM}/clients?clientId=account-console")
    assert isinstance(console, list)
    if console:
        admin.call(
            "PUT",
            f"{REALM}/clients/{console[0]['id']}",
            {**console[0], "enabled": False},
        )
    actions = admin.call("GET", f"{REALM}/authentication/required-actions")
    assert isinstance(actions, list)
    for action in actions:
        if action["alias"] in BLOCKED_ACTIONS and action["enabled"]:
            admin.call(
                "PUT",
                f"{REALM}/authentication/required-actions/{action['alias']}",
                {**action, "enabled": False},
            )
    for username in DEMO_USERS:
        user = demo_user(admin, username)
        path = f"{REALM}/users/{user['id']}"
        admin.call("DELETE", f"{path}/role-mappings/clients/{account_id}", [manage])
        creds = admin.call("GET", f"{path}/credentials")
        assert isinstance(creds, list)
        for cred in creds:
            if cred["type"] != "password":
                admin.call("DELETE", f"{path}/credentials/{cred['id']}")
        admin.call("PUT", path, {**user, "requiredActions": []})
        admin.call(
            "PUT",
            f"{path}/reset-password",
            {"type": "password", "value": DEMO_PASSWORD, "temporary": False},
        )
        print(f"{username}: demo password set")


def main() -> None:
    env = kc.read_env()
    base = (
        env.get("HOSTED_KEYCLOAK_URL") or "https://needtoknow-keycloak.onrender.com"
    ).rstrip("/")
    username = env.get("HOSTED_KC_ADMIN_USERNAME") or "ntk-admin"
    admin = kc.try_sign_in(base, username, env.get("HOSTED_KC_ADMIN_PASSWORD", ""))
    if admin is None:
        sys.exit(f"{username} could not sign in to {base}.")
    if "--check" not in sys.argv[1:]:
        lock_down(admin)
    if not report(admin):
        sys.exit("Some of the demo lockdown is not in place.")


if __name__ == "__main__":
    main()
