"""The Keycloak realm generated from the org file."""

import json
from typing import Any

from ntk.seed.org import load_org
from ntk.seed.realm import REALM_FILE, group_paths, render_realm

ACME = load_org()
REALM: dict[str, Any] = json.loads(REALM_FILE.read_text(encoding="utf-8"))
USERS = {u["username"]: u for u in REALM["users"]}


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
    [client] = REALM["clients"]
    assert client["secret"] == "${KEYCLOAK_CLIENT_SECRET}"  # noqa: S105 - a placeholder
