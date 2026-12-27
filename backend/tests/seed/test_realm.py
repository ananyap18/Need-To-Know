"""The Keycloak realm generated from the org file."""

import json
from typing import Any

from ntk.config import Settings
from ntk.seed.org import load_org
from ntk.seed.realm import (
    HOSTED_FILE,
    REALM_FILE,
    group_paths,
    render_hosted_realm,
    render_realm,
)

ACME = load_org()
REALM: dict[str, Any] = json.loads(REALM_FILE.read_text(encoding="utf-8"))
USERS = {u["username"]: u for u in REALM["users"]}
CLIENTS = {c["clientId"]: c for c in REALM["clients"]}


def test_the_committed_realm_is_what_the_generator_makes() -> None:
    assert REALM_FILE.read_text(encoding="utf-8") == render_realm(ACME), "run `uv run ntk generate`"


def test_every_person_is_a_user_and_only_leavers_are_disabled() -> None:
    assert set(USERS) == set(ACME.person)
    disabled = {name for name, u in USERS.items() if not u["enabled"]}
    assert disabled == {p.name for p in ACME.people if p.status != "active"} == {"tess"}


def test_keycloak_groups_imply_the_same_memberships_as_the_org_file() -> None:
    for name, user in USERS.items():
        # A member of /a/b/c is, by nesting, in a, b and c.
        implied = {part for path in user["groups"] for part in path.strip("/").split("/")}
        assert implied == ACME.groups_of(name), name


def test_every_group_appears_once_in_the_tree() -> None:
    def walk(groups: list[dict[str, Any]]) -> list[str]:
        return [n for g in groups for n in (g["name"], *walk(g["subGroups"]))]

    names = walk(REALM["groups"])
    assert sorted(names) == sorted(ACME.group)
    assert group_paths(ACME)["platform"] == "/all-staff/engineering/platform"


def test_the_realm_holds_no_credentials_and_keeps_the_secret_placeholder() -> None:
    assert all("credentials" not in u for u in REALM["users"])
    assert CLIENTS["needtoknow"]["secret"] == "${KEYCLOAK_CLIENT_SECRET}"  # noqa: S105
    assert "secret" not in CLIENTS["needtoknow-agents"]


def test_agents_sign_in_with_pkce_and_get_tokens_only_for_the_mcp_server() -> None:
    agents = CLIENTS["needtoknow-agents"]
    assert agents["publicClient"] and agents["standardFlowEnabled"]
    assert not agents["directAccessGrantsEnabled"] and not agents["implicitFlowEnabled"]
    assert agents["attributes"]["pkce.code.challenge.method"] == "S256"
    # exact callbacks only; Keycloak ignores the port of a loopback redirect
    assert agents["redirectUris"] == [
        "http://localhost/callback",
        "http://127.0.0.1/callback",
        "https://claude.ai/api/mcp/auth_callback",
    ]
    audiences = [
        m["config"]["included.custom.audience"]
        for m in agents["protocolMappers"]
        if m["protocolMapper"] == "oidc-audience-mapper"
    ]
    assert audiences == [Settings().ntk_mcp_audience]


def test_the_hosted_realm_allows_no_local_web_addresses() -> None:
    assert HOSTED_FILE.read_text(encoding="utf-8") == render_hosted_realm(ACME), "ntk generate"
    hosted = {c["clientId"]: c for c in json.loads(HOSTED_FILE.read_text())["clients"]}
    web = hosted["needtoknow"]
    assert web["redirectUris"] == ["${APP_URL}/api/auth/callback"]
    assert web["webOrigins"] == ["${APP_URL}"]
    assert not any("localhost" in str(v) or "127.0.0.1" in str(v) for v in web.values())
    # the agents sign in on people's own machines: their loopback callbacks stay
    assert hosted["needtoknow-agents"] == CLIENTS["needtoknow-agents"]
    assert set(hosted) == set(CLIENTS)
