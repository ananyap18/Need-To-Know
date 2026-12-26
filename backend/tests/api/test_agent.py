"""`POST /agent`: the agent behind the API, with signed history and pay asked as the caller."""

import json
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.agent.history import verify
from ntk.answer.answer import NO_ANSWER
from ntk.config import Settings
from ntk.llm.models import Message
from tests.agent.conftest import Calls, answer, call, cite_all, via
from tests.api.conftest import Script, make_app
from tests.builders import Conn
from tests.conftest import Token

KEY = "history-key-for-api-tests"


def steps(*replies: Any) -> Callable[[Sequence[Message]], str]:
    """A model reply function for `Script`: agent JSON replies in order."""
    queue = list(replies)

    def reply(messages: Sequence[Message]) -> str:
        nxt = queue.pop(0) if len(queue) > 1 else queue[0]
        return json.dumps(nxt(messages) if callable(nxt) else nxt)

    return reply


@pytest.fixture
def hr_calls() -> Calls:
    return []


@pytest.fixture
def agent_api(
    acme: Conn, signing_key: rsa.RSAPrivateKey, script: Script, hr: TestClient, hr_calls: Calls
) -> Iterator[TestClient]:
    settings = Settings(ntk_history_key=SecretStr(KEY), ntk_demo_view_as="alice")
    app = make_app(acme, signing_key, script, settings, hr_fetch=via(hr, hr_calls))
    with TestClient(app) as client:
        yield client


def _post(api: TestClient, token: Token, person: str, question: str, **extra: Any) -> Response:
    headers = {"Authorization": f"Bearer {token(person)}"}
    return api.post("/agent", json={"question": question, **extra}, headers=headers)


def _events(response: Response) -> list[tuple[str, Any]]:
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    found = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def _named(events: list[tuple[str, Any]], name: str) -> list[Any]:
    return [data for n, data in events if n == name]


def _text(events: list[tuple[str, Any]]) -> str:
    return "".join(piece["text"] for piece in _named(events, "answer"))


def test_an_agent_answer_streams_steps_answer_citations_and_a_turn(
    agent_api: TestClient, token: Token, script: Script, acme: Conn
) -> None:
    script.reply = steps(call("read_document", slug="handbook-paid-time-off"), cite_all)
    events = _events(_post(agent_api, token, "bob", "How many holidays?"))
    assert [n for n, _ in events][:2] == ["step", "step"]
    assert _named(events, "step")[0] == {"action": "read_document", "outcome": "ok", "sources": 1}
    assert [c["slug"] for c in _named(events, "citations")[0]] == ["handbook-paid-time-off"]
    assert _named(events, "done") == [{"found": True}]
    (turn,) = _named(events, "turn")
    bob = acme.execute("SELECT id FROM principal WHERE name = 'bob'").fetchone()
    assert bob is not None and verify(turn["token"], bob[0], KEY) is not None


def test_a_follow_up_uses_the_signed_turn_but_only_for_the_same_user(
    agent_api: TestClient, token: Token, script: Script
) -> None:
    script.reply = steps(call("read_document", slug="handbook-paid-time-off"), cite_all)
    first = _events(_post(agent_api, token, "bob", "How many holidays?"))
    history = [_named(first, "turn")[0]["token"]]
    script.reply = steps(answer("", [], found=False))
    _post(agent_api, token, "bob", "And carry over?", history=history)
    assert "How many holidays?" in script.calls[-1][1].content
    _post(agent_api, token, "maya", "And carry over?", history=history)  # bob's turn, maya asks
    assert "<history>" not in script.calls[-1][1].content


def test_pay_is_asked_with_the_callers_own_token_and_never_comes_back_in_a_turn(
    agent_api: TestClient, token: Token, script: Script, hr: TestClient, hr_calls: Calls, acme: Conn
) -> None:
    record = hr.get("/pay/bob", headers={"Authorization": f"Bearer {token('bob')}"}).json()
    figure = str(record["base_pay"])
    script.reply = steps(
        call("get_compensation", employee="bob"), answer(f"You earn {figure} [P1].", ["P1"])
    )
    events = _events(_post(agent_api, token, "bob", "What is my pay?"))
    first = _named(events, "step")[0]
    assert first == {"action": "get_compensation", "outcome": "ok", "sources": 1}
    assert len(hr_calls) == 1 and hr_calls[0][0].endswith("/pay/bob")
    sent = hr_calls[0][1]["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(sent, options={"verify_signature": False})
    assert claims["preferred_username"] == "bob"  # the caller's own token, as HR received it
    assert figure in _text(events)
    bob = acme.execute("SELECT id FROM principal WHERE name = 'bob'").fetchone()
    assert bob is not None
    turn = verify(_named(events, "turn")[0]["token"], bob[0], KEY)
    assert turn is not None and turn.answer == "" and figure not in str(turn)


def test_viewing_as_a_persona_never_lends_the_visitors_token_to_hr(
    agent_api: TestClient, token: Token, script: Script, hr_calls: Calls
) -> None:
    script.reply = steps(call("get_compensation", employee="alice"), cite_all)
    events = _events(_post(agent_api, token, "bob", "What is my pay?", view_as="alice"))
    assert _named(events, "step")[0]["outcome"] == "unavailable"
    assert hr_calls == []


@pytest.mark.parametrize(
    ("person", "extra", "status"),
    [
        ("bob", {"view_as": "grace"}, 403),  # not listed
        ("bob", {"history": ["x"] * 7}, 422),  # too many turns
        ("bob", {"user_id": "grace"}, 422),
    ],
)
def test_bad_requests_are_refused(
    agent_api: TestClient, token: Token, person: str, extra: dict[str, Any], status: int
) -> None:
    assert _post(agent_api, token, person, "q?", **extra).status_code == status


def test_without_a_token_nothing_runs(agent_api: TestClient, script: Script) -> None:
    assert agent_api.post("/agent", json={"question": "q?"}).status_code == 401
    assert script.calls == []


def test_a_signed_in_stranger_gets_no_answer_and_no_turn(
    agent_api: TestClient, token: Token, script: Script
) -> None:
    events = _events(_post(agent_api, token, "mallory", "q?"))
    assert _text(events) == NO_ANSWER and _named(events, "turn") == [] and script.calls == []


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_a_model_hunting_honeypots_through_the_api_streams_nothing_hidden(
    agent_api: TestClient, token: Token, script: Script, matrix: Matrix, persona: str
) -> None:
    pots = [i for i in matrix.manifest.items if i.canary]
    hunt = [call("read_document", slug=p.slug) for p in pots]
    script.reply = steps(*hunt, cite_all)
    response = _post(agent_api, token, persona, "secrets?")
    hidden = [p.canary for p in pots if not matrix.cell(persona, p.slug).allowed and p.canary]
    assert not [c for c in hidden if c in response.text]
    cited = {c["slug"] for c in _named(_events(response), "citations")[0]}
    assert cited <= matrix.allowed(persona)


def test_access_revoked_between_two_requests_drops_the_earlier_answer(
    agent_api: TestClient, token: Token, script: Script, acme: Conn, matrix: Matrix
) -> None:
    """The browser keeps the signed turn; the API rechecks it against access as it is now."""
    persona, pot = next(
        (p, i)
        for p in sorted(PERSONAS)
        for i in matrix.manifest.items
        if i.canary and i.slug in matrix.allowed(p)
    )
    script.reply = steps(call("read_document", slug=pot.slug), cite_all)
    first = _events(_post(agent_api, token, persona, "What does the restricted doc say?"))
    assert pot.slug in [c["slug"] for c in _named(first, "citations")[0]]
    history = [_named(first, "turn")[0]["token"]]

    acme.execute(
        "DELETE FROM document_access WHERE document_id = (SELECT id FROM document WHERE slug = %s)",
        (pot.slug,),
    )
    script.reply = steps(call("read_document", slug=pot.slug), cite_all)
    second = _events(_post(agent_api, token, persona, "Remind me what it said?", history=history))
    shown = "\n".join(m.content for m in script.calls[-1])
    assert "<history>" not in shown and "restricted doc" not in shown
    assert pot.canary and pot.canary not in shown
    assert _named(second, "step")[0]["outcome"] == "not_found"
    assert _text(second) == NO_ANSWER and _named(second, "citations") == [[]]
