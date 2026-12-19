"""`POST /admin/explain`: admins get the matrix's decision; everyone else gets one refusal."""

import logging
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from httpx2 import Response

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.config import Settings
from tests.api.conftest import Script, make_app, unconfigured
from tests.builders import Conn
from tests.conftest import SEARCH_ADMIN, Token, realm_groups

ADMIN = SEARCH_ADMIN


def _explain(api: TestClient, token: Token, asker: str, **body: Any) -> Response:
    return api.post(
        "/admin/explain", json=body, headers={"Authorization": f"Bearer {token(asker)}"}
    )


def test_an_admin_sees_why_bob_cannot_see_the_hiring_plan(api: TestClient, token: Token) -> None:
    response = _explain(api, token, ADMIN, user="bob", document="hr-hiring-plan")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["allowed"], body["shared_with"], body["matches"]) == (
        False,
        ["leadership", "people"],
        [],
    )
    assert body["reason"].startswith("bob is not on the access list (leadership, people)")
    assert {"name": "engineering", "kind": "group", "via": ["bob", "platform", "engineering"]} in (
        body["acts_as"]
    )
    assert body["acts_as"][0] == {"name": "bob", "kind": "user", "via": ["bob"]}


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_an_admins_answers_match_the_matrix(
    api: TestClient, token: Token, matrix: Matrix, persona: str
) -> None:
    for pot in (i for i in matrix.manifest.items if i.canary):
        body = _explain(api, token, ADMIN, user=persona, document=pot.slug).json()
        cell = matrix.cell(persona, pot.slug)
        assert (body["allowed"], body["reason"]) == (cell.allowed, cell.reason), pot.slug


@pytest.mark.parametrize("persona", sorted(set(PERSONAS) - {ADMIN}))
def test_everyone_else_gets_the_same_refusal_for_any_document(
    api: TestClient, token: Token, persona: str
) -> None:
    replies = [
        _explain(api, token, persona, user="bob", document=doc)
        for doc in ("hr-hiring-plan", "no-such-doc")
    ]
    assert [(r.status_code, r.json()) for r in replies] == [(403, {"detail": "Not allowed"})] * 2


@pytest.mark.parametrize(
    ("asker", "claims"),
    [
        ("someone-new", {}),  # signed in, but not an Acme user
        (ADMIN, {"groups": [g for g in realm_groups(ADMIN) if "search-admins" not in g]}),
        ("bob", {"groups": [*realm_groups("bob"), "/search-admins"]}),  # the database says no
    ],
)
def test_strangers_and_admins_dropped_in_keycloak_are_refused(
    api: TestClient, token: Token, asker: str, claims: dict[str, Any]
) -> None:
    response = api.post(
        "/admin/explain",
        json={"user": "bob", "document": "hr-hiring-plan"},
        headers={"Authorization": f"Bearer {token(asker, **claims)}"},
    )
    assert response.status_code == 403


def test_a_refusal_is_logged_with_the_username_only(
    api: TestClient, token: Token, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="ntk.api.app"):
        _explain(api, token, "bob", user="grace", document="hr-hiring-plan")
    assert [r.getMessage() for r in caplog.records] == ["admin explain refused for bob"]


def test_without_a_token_nothing_is_explained(api: TestClient) -> None:
    response = api.post("/admin/explain", json={"user": "bob", "document": "hr-hiring-plan"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"user": "bob"},
        {"user": "", "document": "hr-hiring-plan"},
        {"user": "bob", "document": "hr-hiring-plan", "view_as": ADMIN},  # no persona lending
    ],
)
def test_invalid_requests_are_refused(api: TestClient, token: Token, body: dict[str, Any]) -> None:
    assert _explain(api, token, ADMIN, **body).status_code == 422


def test_view_as_listing_the_admin_lends_no_admin_rights(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, token: Token
) -> None:
    settings = Settings(ntk_demo_view_as=ADMIN)
    with TestClient(make_app(acme, signing_key, script, settings=settings)) as client:
        response = _explain(client, token, "bob", user="bob", document="hr-hiring-plan")
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"user": "nobody", "document": "hr-hiring-plan"}, "No user named 'nobody'"),
        ({"user": "bob", "document": "no-such-doc"}, "No document with slug 'no-such-doc'"),
    ],
)
def test_an_admin_is_told_about_unknown_names(
    api: TestClient, token: Token, body: dict[str, str], detail: str
) -> None:
    response = _explain(api, token, ADMIN, **body)
    assert (response.status_code, response.json()) == (404, {"detail": detail})


def test_each_explanation_is_audited_as_the_admin(
    api: TestClient, token: Token, acme: Conn
) -> None:
    _explain(api, token, ADMIN, user="bob", document="hr-hiring-plan")
    rows = acme.execute(
        "SELECT p.name, e.question FROM audit_event e JOIN principal p ON p.id = e.user_id "
        "WHERE e.action = 'explain'"
    ).fetchall()
    assert rows == [(ADMIN, "why can bob see hr-hiring-plan")]


def test_without_the_database_login_the_api_refuses(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, token: Token
) -> None:
    with TestClient(make_app(acme, signing_key, script, connection=unconfigured)) as client:
        response = _explain(client, token, ADMIN, user="bob", document="hr-hiring-plan")
    assert response.status_code == 503
