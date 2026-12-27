"""The Keycloak realm for Acme, generated from the org file so sign-in and data never drift.

`infra/keycloak/realm-base.json` holds the hand-written settings (the client, token lifetimes);
this module adds Acme's groups and users and writes `infra/keycloak/realms/acme-realm.json`,
which Keycloak imports, and `infra/keycloak/hosted/acme-realm.json` for a hosted Keycloak:
the same realm with the web app's local addresses replaced by `${APP_URL}`, which Keycloak fills
from its environment at import (D-064). Users get no passwords: nothing secret is generated into
git. The demo signs in through the audited "view as" switch (D-006); tests set passwords at
runtime.
"""

import json
from pathlib import Path
from typing import Any

from ntk.seed.org import REPO_ROOT, Org

KEYCLOAK_DIR = REPO_ROOT / "infra" / "keycloak"
BASE_FILE = KEYCLOAK_DIR / "realm-base.json"
REALM_FILE = KEYCLOAK_DIR / "realms" / "acme-realm.json"
HOSTED_FILE = KEYCLOAK_DIR / "hosted" / "acme-realm.json"
WEB_CLIENT = "needtoknow"
# The web app's sign-in callback (frontend/src/lib/oidc.ts) on the hosted app's address.
HOSTED_CALLBACK = "${APP_URL}/api/auth/callback"


def group_paths(org: Org) -> dict[str, str]:
    """Group name -> Keycloak path, e.g. platform -> /all-staff/engineering/platform."""
    parent = {sub: g.name for g in org.group.values() for sub in g.subgroups}

    def path(name: str) -> str:
        return (path(parent[name]) if name in parent else "") + "/" + name

    return {name: path(name) for name in org.group}


def build_realm(org: Org, base: dict[str, Any]) -> dict[str, Any]:
    nested = {sub for g in org.group.values() for sub in g.subgroups}

    def group(name: str) -> dict[str, Any]:
        g = org.group[name]
        return {
            "name": name,
            "attributes": {"display_name": [g.display_name]},
            "subGroups": [group(sub) for sub in g.subgroups],
        }

    paths = group_paths(org)
    users = []
    for p in org.people:
        first, _, last = p.display_name.partition(" ")
        direct = [g for g, members in org.direct_members.items() if p.name in members]
        users.append(
            {
                "username": p.name,
                "email": org.email(p.name),
                "emailVerified": True,
                "firstName": first,
                "lastName": last,
                "enabled": p.status == "active",
                "groups": sorted(paths[g] for g in direct),
            }
        )
    return {
        **base,
        "groups": [group(name) for name in org.group if name not in nested],
        "users": users,
    }


def hosted(realm: dict[str, Any]) -> dict[str, Any]:
    """The realm for a hosted Keycloak: the web app accepts only its own exact callback.

    Agents keep their loopback callbacks: they run on people's own machines, where a loopback
    redirect is how native apps sign in (RFC 8252), and Keycloak ignores its port.
    """
    clients = []
    for client in realm["clients"]:
        if client["clientId"] == WEB_CLIENT:
            attributes = {
                k: v for k, v in client["attributes"].items() if k != "post.logout.redirect.uris"
            }
            client = {
                **client,
                "description": "The NeedToKnow web app, hosted: only its own sign-in callback.",
                "redirectUris": [HOSTED_CALLBACK],
                "webOrigins": ["${APP_URL}"],
                "attributes": attributes,
            }
        clients.append(client)
    return {**realm, "clients": clients}


def _dump(realm: dict[str, Any]) -> str:
    return json.dumps(realm, indent=2, ensure_ascii=False) + "\n"


def render_realm(org: Org, base_file: Path = BASE_FILE) -> str:
    base = json.loads(base_file.read_text(encoding="utf-8"))
    return _dump(build_realm(org, base))


def render_hosted_realm(org: Org, base_file: Path = BASE_FILE) -> str:
    base = json.loads(base_file.read_text(encoding="utf-8"))
    return _dump(hosted(build_realm(org, base)))


def write_realm(org: Org, path: Path = REALM_FILE, hosted_path: Path = HOSTED_FILE) -> None:
    path.write_text(render_realm(org), encoding="utf-8")
    hosted_path.parent.mkdir(exist_ok=True)
    hosted_path.write_text(render_hosted_realm(org), encoding="utf-8")
