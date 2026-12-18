"""The Keycloak realm for Acme, generated from the org file so sign-in and data never drift.

`infra/keycloak/realm-base.json` holds the hand-written settings (the client, token lifetimes);
this module adds Acme's groups and users and writes `infra/keycloak/realms/acme-realm.json`,
which Keycloak imports. Users get no passwords: nothing secret is generated into git. The demo
signs in through the audited "view as" switch (D-006); tests set passwords at runtime.
"""

import json
from pathlib import Path
from typing import Any

from ntk.seed.org import REPO_ROOT, Org

KEYCLOAK_DIR = REPO_ROOT / "infra" / "keycloak"
BASE_FILE = KEYCLOAK_DIR / "realm-base.json"
REALM_FILE = KEYCLOAK_DIR / "realms" / "acme-realm.json"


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


def render_realm(org: Org, base_file: Path = BASE_FILE) -> str:
    base = json.loads(base_file.read_text(encoding="utf-8"))
    return json.dumps(build_realm(org, base), indent=2, ensure_ascii=False) + "\n"


def write_realm(org: Org, path: Path = REALM_FILE) -> None:
    path.write_text(render_realm(org), encoding="utf-8")
