"""Chat history: signed by the server, re-checked against current access every turn."""

import json
from collections.abc import Callable
from uuid import uuid4

import pytest

from ntk.acl.matrix import PERSONAS, Matrix, load_matrix
from ntk.acl.resolver import principals_of
from ntk.agent.history import MAX_AGE, MAX_TOKEN, MAX_TURNS, Turn, recheck, sign, verify
from ntk.agent.hr import HrClient
from ntk.agent.loop import AgentResult, run_agent
from ntk.agent.tools import ToolContext
from ntk.answer.answer import NO_ANSWER
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel
from tests.agent.conftest import answer, call, cite_all, script
from tests.builders import Conn
from tests.roles import app_role

KEY = "history-key-for-tests-only"
MATRIX = load_matrix()
POTS = [i for i in MATRIX.manifest.items if i.canary]
PTO = "handbook-paid-time-off"


def _revoke(acme: Conn, slug: str) -> None:
    acme.execute(
        "DELETE FROM document_access WHERE document_id = (SELECT id FROM document WHERE slug = %s)",
        (slug,),
    )


def _ctx(acme: Conn, person: str, groups: list[str] | None = None) -> ToolContext:
    return ToolContext(
        acme, principals_of(acme, person)[person].id, make_embedder("fake"), groups=groups
    )


def _run(ctx: ToolContext, question: str, model: FakeModel, history: list[Turn]) -> AgentResult:
    with app_role(ctx.conn):
        return run_agent(ctx, question, model=model, history=history)


@pytest.fixture
def first_turn(acme: Conn) -> Turn:
    """Bob asks about holidays; the answer cites the paid time off handbook."""
    model = script(call("read_document", slug=PTO), cite_all)
    result = _run(_ctx(acme, "bob"), "How many holidays do I get?", model, [])
    assert result.found and result.turn.shown == (PTO,)
    return result.turn


def _shown(model: FakeModel) -> str:
    return model.calls[0][1].content  # the first user message: history, then the question


# --- Signing ------------------------------------------------------------------------------------


def test_a_signed_turn_comes_back_only_for_its_user_and_unchanged() -> None:
    bob, other = uuid4(), uuid4()
    turn = Turn("q?", "a [S1].", ("some-doc",))
    token = sign(turn, bob, KEY, now=1000)
    assert verify(token, bob, KEY, now=1000 + MAX_AGE) == turn
    assert verify(token, other, KEY, now=1000) is None
    assert verify(token, bob, "another-key", now=1000) is None
    assert verify(token, bob, KEY, now=1000 + MAX_AGE + 1) is None  # too old
    assert verify(token, bob, KEY, now=999) is None  # from the future
    assert verify(token, bob, "", now=1000) is None


@pytest.mark.parametrize(
    "tamper",
    [
        lambda t: t.replace(t.split(".")[0], t.split(".")[0][:-2] + "AA"),
        lambda t: t.split(".")[0] + ".",
        lambda t: "garbage",
        lambda t: "",
        lambda t: t + "x",
    ],
)
def test_a_tampered_token_is_ignored(tamper: Callable[[str], str]) -> None:
    bob = uuid4()
    token = sign(Turn("q?", "a", ()), bob, KEY)
    assert verify(tamper(token), bob, KEY) is None


def test_signing_needs_a_key() -> None:
    with pytest.raises(ValueError, match="NTK_HISTORY_KEY"):
        sign(Turn("q", "a", ()), uuid4(), "")


# --- Re-checking against current access ---------------------------------------------------------


def test_a_follow_up_sees_the_earlier_answer_while_access_is_unchanged(
    acme: Conn, first_turn: Turn
) -> None:
    model = script(answer("", [], found=False))
    _run(_ctx(acme, "bob"), "And how many carry over?", model, [first_turn])
    shown = _shown(model)
    assert first_turn.question in shown and "<answered>" in shown
    assert "[S1]" not in shown  # old source ids are stripped: they mean nothing now


def test_revoking_access_mid_conversation_drops_the_answer_built_on_it(
    acme: Conn, first_turn: Turn
) -> None:
    _revoke(acme, PTO)
    model = script(answer("", [], found=False))
    result = _run(_ctx(acme, "bob"), "And how many carry over?", model, [first_turn])
    assert first_turn.question not in _shown(model) and "<history>" not in _shown(model)
    assert not result.found


def test_a_token_without_the_group_drops_the_answer_too(acme: Conn, first_turn: Turn) -> None:
    model = script(answer("", [], found=False))
    _run(_ctx(acme, "bob", groups=[]), "And how many carry over?", model, [first_turn])
    assert "<history>" not in _shown(model)


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_a_turn_citing_a_hidden_honeypot_never_reaches_the_model(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    ctx = _ctx(acme, persona)
    for pot in POTS:
        turn = Turn(f"about {pot.slug}?", f"{pot.canary} [S1]", (pot.slug,))
        with app_role(acme):
            kept = recheck(ctx, [turn])
        assert kept == ([turn] if matrix.cell(persona, pot.slug).allowed else []), pot.slug


def test_an_answer_rests_on_what_it_was_shown_not_only_what_it_cited(acme: Conn) -> None:
    """The review's case: the model reads two documents, writes from both, cites one. Losing
    the uncited one must still drop the answer from the conversation."""
    hidden = "handbook-expenses-and-reimbursements"
    model = script(
        call("read_document", slug=hidden),
        call("read_document", slug=PTO),
        answer("Facts from both [S2].", ["S2"]),
    )
    first = _run(_ctx(acme, "bob"), "Expenses and holidays?", model, []).turn
    assert first.answer and first.shown == tuple(sorted({hidden, PTO}))
    _revoke(acme, hidden)
    follow_up = script(answer("", [], found=False))
    _run(_ctx(acme, "bob"), "And then?", follow_up, [first])
    assert "<history>" not in _shown(follow_up)


def test_a_follow_up_rests_on_the_earlier_answers_it_was_shown(
    acme: Conn, first_turn: Turn
) -> None:
    """A second answer may repeat the first; revoking the first's document drops both."""
    model = script(call("read_document", slug="handbook-expenses-and-reimbursements"), cite_all)
    second = _run(_ctx(acme, "bob"), "And expenses?", model, [first_turn]).turn
    assert PTO in second.shown
    _revoke(acme, PTO)
    follow_up = script(answer("", [], found=False))
    _run(_ctx(acme, "bob"), "And then?", follow_up, [first_turn, second])
    assert "<history>" not in _shown(follow_up)


def test_a_turn_never_signs_longer_than_the_api_accepts() -> None:
    bob = uuid4()
    for answer_text in ("é" * 20_000, "word " * 10_000):
        turn = Turn("q?", answer_text, ("some-doc",))
        token = sign(turn, bob, KEY)
        back = verify(token, bob, KEY)
        assert len(token) <= MAX_TOKEN and back is not None
        assert back.answer and answer_text.startswith(back.answer) and back.shown == turn.shown
    huge = Turn("q?", "a", tuple(f"doc-{i}" for i in range(5_000)))
    assert verify(sign(huge, bob, KEY), bob, KEY) == Turn("q?", "", ())


def test_a_non_ascii_token_is_ignored_not_an_error() -> None:
    assert verify("abc.é", uuid4(), KEY) is None


def test_only_the_last_turns_are_kept_and_answers_resting_on_nothing_lose_their_text(
    acme: Conn,
) -> None:
    turns = [Turn(f"q{i}?", f"claimed fact {i}", ()) for i in range(MAX_TURNS + 3)]
    ctx = _ctx(acme, "bob")  # look the user up before acting as the app role
    with app_role(acme):
        kept = recheck(ctx, turns)
    assert [t.question for t in kept] == [t.question for t in turns[-MAX_TURNS:]]
    assert all(t.answer == "" for t in kept)


def test_history_is_context_not_a_source(acme: Conn, first_turn: Turn) -> None:
    """Citing an id from an earlier turn, without finding it again now, is no answer."""
    model = script(answer("25 days [S1].", ["S1"]))
    result = _run(_ctx(acme, "bob"), "So how many again?", model, [first_turn])
    assert (result.text, result.found) == (NO_ANSWER, False)


# --- Private answers ----------------------------------------------------------------------------


def test_a_pay_answer_leaves_only_its_question_in_the_conversation(acme: Conn) -> None:
    figure = 76543
    record = json.dumps({"employee": "bob", "base_pay": figure}).encode()
    hr = HrClient("http://hr", "token-not-real", lambda url, headers: (200, record))
    ctx = ToolContext(acme, principals_of(acme, "bob")["bob"].id, make_embedder("fake"), hr=hr)
    model = script(call("get_compensation", employee="bob"), answer(f"{figure} [P1].", ["P1"]))
    result = _run(ctx, "What is my pay?", model, [])
    assert result.found and str(figure) in result.text
    assert result.turn == Turn("What is my pay?", "", ())
    follow_up = script(answer("", [], found=False))
    _run(_ctx(acme, "bob"), "And last year?", follow_up, [result.turn])
    assert "What is my pay?" in _shown(follow_up) and str(figure) not in _shown(follow_up)


def test_a_turn_is_safe_to_sign_and_send_back(acme: Conn, first_turn: Turn) -> None:
    bob = principals_of(acme, "bob")["bob"].id
    back = verify(sign(first_turn, bob, KEY), bob, KEY)
    assert back == first_turn
