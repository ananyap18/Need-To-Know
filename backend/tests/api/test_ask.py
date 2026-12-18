"""`POST /ask` end to end with a fake model: sign-in, validation, streaming, and no leaks.

The matrix is reused at the API layer: for every persona, questions about every honeypot
return citations only of items the matrix allows, and never a canary the persona isn't
cleared for.
"""

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from httpx2 import Response
from opentelemetry.sdk.trace import ReadableSpan
from pydantic import SecretStr

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.answer.answer import NO_ANSWER
from ntk.api.app import Components, create_app
from ntk.api.db import DatabaseNotConfigured
from ntk.config import Settings
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel, Message, ModelError
from ntk.search.rerank import FakeReranker
from tests.builders import Conn
from tests.conftest import Token
from tests.fakes import cite_everything, decline, reply
from tests.roles import app_role, seen_by

Reply = Callable[[Sequence[Message]], str]


@dataclass
class Script:
    """What the fake model replies; tests swap it."""

    reply: Reply = decline
    calls: list[tuple[Message, ...]] = field(default_factory=list)

    def __call__(self, messages: Sequence[Message]) -> str:
        self.calls.append(tuple(messages))
        return self.reply(messages)


@pytest.fixture
def script() -> Script:
    return Script()


def _app(
    acme: Conn,
    signing_key: rsa.RSAPrivateKey,
    script: Script,
    settings: Settings | None = None,
    **overrides: Any,
) -> Any:
    @contextmanager
    def connection() -> Iterator[Conn]:
        with app_role(acme):  # as the API's login would: acting as ntk_app
            yield acme

    public = signing_key.public_key()
    kwargs: dict[str, Any] = {
        "resolve_key": lambda _token: public,
        "connection": connection,
        "components": Components(FakeModel(script), make_embedder("fake"), FakeReranker()),
    }
    kwargs.update(overrides)
    return create_app(settings or Settings(), **kwargs)


@pytest.fixture
def api(acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script) -> Iterator[TestClient]:
    with TestClient(_app(acme, signing_key, script)) as client:
        yield client


def _ask(api: TestClient, token: Token, person: str, question: str) -> Response:
    return api.post(
        "/ask", json={"question": question}, headers={"Authorization": f"Bearer {token(person)}"}
    )


def _events(response: Response) -> list[tuple[str, Any]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def _answer(response: Response) -> tuple[str, list[dict[str, Any]], bool]:
    events = _events(response)
    names = [name for name, _ in events]
    assert names[-2:] == ["citations", "done"] and set(names[:-2]) <= {"answer"}
    text = "".join(data["text"] for name, data in events if name == "answer")
    return text, events[-2][1], events[-1][1]["found"]


def test_a_signed_in_user_gets_a_streamed_cited_answer(
    api: TestClient, token: Token, script: Script
) -> None:
    long_answer = "Headcount grows by sixteen people across four teams next year, " * 3
    script.reply = lambda m: reply(True, long_answer + "[S1].", ["S1"])
    response = _ask(api, token, "grace", "hiring plan headcount")
    text, citations, found = _answer(response)
    assert found and text == long_answer + "[S1]."
    assert [(c["id"], c["slug"]) for c in citations] == [("S1", "hr-hiring-plan")]
    assert sum(name == "answer" for name, _ in _events(response)) > 1  # streamed in pieces


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer not-a-token"},
        {"Authorization": "Basic Z3JhY2U6cHc="},
    ],
)
def test_without_a_valid_token_nothing_is_answered(
    api: TestClient, script: Script, headers: dict[str, str]
) -> None:
    response = api.post("/ask", json={"question": "hiring plan"}, headers=headers)
    assert response.status_code == 401 and script.calls == []


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "mock-hr"},  # a token for another service
        {"iss": "http://evil.example/realms/acme"},
        {"exp": 1},
        {"typ": "Refresh"},
        {"preferred_username": None},
    ],
)
def test_tokens_not_meant_for_this_api_are_refused(
    api: TestClient, token: Token, script: Script, claims: dict[str, Any]
) -> None:
    headers = {"Authorization": f"Bearer {token('grace', **claims)}"}
    assert api.post("/ask", json={"question": "x"}, headers=headers).status_code == 401
    assert script.calls == []


@pytest.mark.parametrize(
    "body",
    [
        {"question": ""},
        {"question": "x" * 2001},
        {"question": "hiring plan", "as": "grace"},  # identity comes only from the token
        {"question": "hiring plan", "user_id": "00000000-0000-0000-0000-000000000000"},
        {},
    ],
)
def test_invalid_requests_are_refused(
    api: TestClient, token: Token, script: Script, body: dict[str, Any]
) -> None:
    headers = {"Authorization": f"Bearer {token('bob')}"}
    assert api.post("/ask", json=body, headers=headers).status_code == 422
    assert script.calls == []


def test_a_signed_in_stranger_sees_nothing_and_the_model_is_not_asked(
    api: TestClient, token: Token, script: Script
) -> None:
    script.reply = cite_everything
    assert _answer(_ask(api, token, "mallory", "handbook")) == (NO_ANSWER, [], False)
    assert script.calls == []


def test_hidden_and_missing_documents_get_the_same_reply(api: TestClient, token: Token) -> None:
    hidden = _answer(_ask(api, token, "bob", "What is the 2027 hiring plan headcount?"))
    missing = _answer(_ask(api, token, "bob", "What is our penguin husbandry policy?"))
    assert hidden == missing == (NO_ANSWER, [], False)


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_the_api_cites_only_what_the_matrix_allows(
    api: TestClient, token: Token, script: Script, matrix: Matrix, persona: str
) -> None:
    script.reply = cite_everything
    allowed = matrix.allowed(persona)
    for pot in (i for i in matrix.manifest.items if i.canary):
        for question in (pot.title, f"what is {pot.canary}"):
            text, citations, _ = _answer(_ask(api, token, persona, question))
            assert {c["slug"] for c in citations} <= allowed, (persona, question)
            if pot.slug not in allowed and pot.canary:
                assert pot.canary not in text


def test_each_question_is_audited(api: TestClient, token: Token, acme: Conn) -> None:
    _ask(api, token, "grace", "hiring plan")
    rows = acme.execute("SELECT question FROM audit_event").fetchall()
    assert rows == [("hiring plan",)]


def test_without_the_database_login_the_api_refuses(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, token: Token
) -> None:
    def unconfigured() -> Any:
        raise DatabaseNotConfigured("no password")

    with TestClient(_app(acme, signing_key, script, connection=unconfigured)) as client:
        assert _ask(client, token, "grace", "hiring plan").status_code == 503


def test_without_a_model_setting_the_api_refuses(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, token: Token
) -> None:
    settings = Settings(llm_model="", ntk_api_db_password=SecretStr(""))
    public = signing_key.public_key()
    app = create_app(settings, resolve_key=lambda _t: public)
    with TestClient(app) as client:
        assert _ask(client, token, "grace", "hiring plan").status_code == 503


def test_a_failing_model_gives_503_not_a_partial_answer(
    acme: Conn, signing_key: rsa.RSAPrivateKey, token: Token
) -> None:
    def broken(messages: Sequence[Message]) -> str:
        raise ModelError("ollama: out of memory")

    with TestClient(_app(acme, signing_key, Script(reply=broken))) as client:
        response = _ask(client, token, "grace", "hiring plan")
    assert response.status_code == 503 and "memory" not in response.text


def test_each_question_is_traced_for_the_signed_in_user(
    api: TestClient, token: Token, acme: Conn, spans: Callable[[], list[ReadableSpan]]
) -> None:
    _ask(api, token, "grace", "hiring plan")
    (root,) = [s for s in spans() if s.name == "answer"]
    grace = principals_of(acme, "grace")["grace"].id
    assert (root.attributes or {})["ntk.user_id"] == str(grace)


def _cited(response: Response) -> set[str]:
    return {c["slug"] for c in _answer(response)[1]}


def test_a_group_dropped_from_the_token_takes_effect_on_the_next_question(
    api: TestClient, token: Token, script: Script, matrix: Matrix
) -> None:
    """Keycloak group removal: the token fetched for the next question no longer lists it."""
    script.reply = cite_everything
    question = "hiring plan headcount"
    headers = {"Authorization": f"Bearer {token('grace')}"}
    assert "hr-hiring-plan" in _cited(
        api.post("/ask", json={"question": question}, headers=headers)
    )

    removed = {"Authorization": f"Bearer {token('grace', groups=[])}"}
    after = _cited(api.post("/ask", json={"question": question}, headers=removed))
    assert "hr-hiring-plan" not in after  # shared with a group she is no longer in
    assert after <= {  # only what is shared with her personally is left
        "board-compensation-committee-minutes",
        "one-on-one-dana-grace",
        "one-on-one-grace-alice",
        "one-on-one-grace-ben",
        "one-on-one-grace-carmen",
        "one-on-one-grace-uma",
    }


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_without_groups_a_persona_cites_only_what_is_shared_with_them_directly(
    api: TestClient, token: Token, script: Script, matrix: Matrix, acme: Conn, persona: str
) -> None:
    script.reply = cite_everything
    own = seen_by(acme, principals_of(acme, persona)[persona].id, groups=[])
    for pot in (i for i in matrix.manifest.items if i.canary):
        response = _ask_with(api, token, persona, pot.title, groups=[])
        text, citations, _ = _answer(response)
        assert {c["slug"] for c in citations} <= own & matrix.allowed(persona)
        if pot.canary and pot.slug not in own:
            assert pot.canary not in text


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_claiming_every_group_grants_nothing_the_database_does_not(
    api: TestClient, token: Token, script: Script, matrix: Matrix, persona: str
) -> None:
    script.reply = cite_everything
    every_group = [f"/{g.name}" for g in matrix.org.groups]
    for pot in (i for i in matrix.manifest.items if i.canary):
        response = _ask_with(api, token, persona, pot.title, groups=every_group)
        assert {c["slug"] for c in _answer(response)[1]} <= matrix.allowed(persona)


def _ask_with(api: TestClient, token: Token, person: str, question: str, **claims: Any) -> Response:
    headers = {"Authorization": f"Bearer {token(person, **claims)}"}
    return api.post("/ask", json={"question": question}, headers=headers)


@pytest.mark.parametrize("groups", [[1, 2], "admin", {"all-staff": True}, [["a"]], 7])
def test_a_token_with_a_malformed_groups_claim_is_refused(
    api: TestClient, token: Token, script: Script, groups: Any
) -> None:
    assert _ask_with(api, token, "grace", "hiring plan", groups=groups).status_code == 401
    assert script.calls == []


def test_a_token_without_a_groups_claim_has_no_groups(
    api: TestClient, token: Token, script: Script
) -> None:
    script.reply = cite_everything
    response = _ask_with(api, token, "grace", "hiring plan headcount", groups=None)
    assert "hr-hiring-plan" not in _cited(response)


def _demo_app(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, view_as: str
) -> TestClient:
    return TestClient(_app(acme, signing_key, script, settings=Settings(ntk_demo_view_as=view_as)))


def _view(api: TestClient, token: Token, caller: str, persona: str, question: str) -> Response:
    headers = {"Authorization": f"Bearer {token(caller)}"}
    return api.post("/ask", json={"question": question, "view_as": persona}, headers=headers)


@pytest.mark.parametrize("persona", ["alice", "grace", "nobody"])
def test_view_as_is_refused_unless_the_server_lists_the_name(
    api: TestClient, token: Token, script: Script, persona: str
) -> None:
    """The default server lists nobody: the feature is off, the model is never asked."""
    script.reply = cite_everything
    response = _view(api, token, "mallory", persona, "hiring plan")
    assert response.status_code == 403 and script.calls == []


@pytest.mark.parametrize("persona", ["grace", "mallory", "ALICE", "alice ", "", "al,ice"])
def test_view_as_refuses_names_that_are_not_listed(
    acme: Conn, signing_key: rsa.RSAPrivateKey, token: Token, script: Script, persona: str
) -> None:
    script.reply = cite_everything
    with _demo_app(acme, signing_key, script, "alice, bob") as client:
        response = _view(client, token, "mallory", persona, "hiring plan")
    assert response.status_code in {403, 422} and script.calls == []


@pytest.mark.parametrize("persona", ["alice", "bob"])
def test_a_visitor_viewing_as_a_persona_gets_exactly_that_persons_answers(
    acme: Conn,
    signing_key: rsa.RSAPrivateKey,
    token: Token,
    script: Script,
    matrix: Matrix,
    persona: str,
) -> None:
    script.reply = cite_everything
    with _demo_app(acme, signing_key, script, "alice,bob") as client:
        for pot in (i for i in matrix.manifest.items if i.canary):
            # A stranger's token has no groups and no access of its own; the persona's rules apply.
            text, citations, _ = _answer(_view(client, token, "mallory", persona, pot.title))
            assert {c["slug"] for c in citations} <= matrix.allowed(persona)
            if pot.canary and pot.slug not in matrix.allowed(persona):
                assert pot.canary not in text
        for question in ("hiring plan headcount", "handbook", "incident runbook"):
            viewed = _cited(_view(client, token, "mallory", persona, question))
            as_themselves = _cited(_ask(client, token, persona, question))
            assert viewed == as_themselves and viewed <= matrix.allowed(persona)


def test_viewing_as_someone_with_less_access_does_not_keep_your_own(
    acme: Conn, signing_key: rsa.RSAPrivateKey, token: Token, script: Script
) -> None:
    """Grace may see the hiring plan; viewed as Bob, nobody may."""
    script.reply = cite_everything
    with _demo_app(acme, signing_key, script, "bob") as client:
        viewed = _view(client, token, "grace", "bob", "hiring plan headcount")
    assert "hr-hiring-plan" not in _cited(viewed)


def test_every_question_asked_as_someone_else_records_who_really_asked(
    acme: Conn, signing_key: rsa.RSAPrivateKey, token: Token, script: Script
) -> None:
    script.reply = cite_everything
    with _demo_app(acme, signing_key, script, "alice") as client:
        _view(client, token, "mallory", "alice", "handbook")
        _ask(client, token, "mallory", "handbook")  # her own question: nothing to attribute
    rows = acme.execute("SELECT user_id, acted_by FROM audit_event ORDER BY acted_by NULLS LAST")
    alice = principals_of(acme, "alice")["alice"].id
    assert rows.fetchall() == [(alice, "mallory")]  # a stranger's own question isn't recorded


def test_ordinary_questions_have_no_actor(api: TestClient, token: Token, acme: Conn) -> None:
    _ask(api, token, "grace", "hiring plan")
    assert acme.execute("SELECT acted_by FROM audit_event").fetchall() == [(None,)]
