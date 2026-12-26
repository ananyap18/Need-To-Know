"""Chat history for follow-up questions, re-checked against current access every turn (D-052).

A `Turn` is what a later question may build on: the question, the answer, and every document
the answer may rest on: each one the model was shown while answering (cited or not), and those
of the earlier turns it was shown. NeedToKnow stores none of it: the server signs each turn
(`sign`) and the client sends the tokens back with its next question (`verify`), so only
turns this server produced, for this user, recently, come back.

Every turn, `recheck` keeps an earlier answer only if the user may still see every document it
rests on, under their current identity and token groups: when access is revoked, answers built
on it leave the conversation at once. Answers from private tools (pay) are never kept, only
their question. There is no answer cache: each answer is computed fresh.
"""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

from ntk.acl.identity import as_user
from ntk.search.engine import require_app_role

if TYPE_CHECKING:
    from ntk.agent.tools import ToolContext

MAX_TURNS = 6  # earlier turns a question may build on
MAX_AGE = 12 * 3600  # seconds a signed turn stays usable
MAX_TOKEN = 20_000  # characters a signed turn may take; the API and web app refuse longer


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str  # "" when there was no answer, or it came from a private tool
    # Slugs of every document the answer may rest on: all must still be visible to keep it.
    shown: tuple[str, ...]


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key: str, payload: str) -> str:
    return _encode(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest())


def sign(turn: Turn, user_id: UUID, key: str, *, now: float | None = None) -> str:
    """A token for the client to send back: the turn, bound to `user_id`, signed with `key`.

    Never longer than `MAX_TOKEN`: a long answer is cut short, and a turn that still doesn't fit
    keeps only its question (a token the API refuses would stall the conversation).
    """
    if not key:
        raise ValueError("NTK_HISTORY_KEY is not set: add it to .env (see .env.example)")
    issued = int(time.time() if now is None else now)

    def token(t: Turn) -> str:
        body = {"u": str(user_id), "t": issued, "q": t.question, "a": t.answer, "s": t.shown}
        payload = _encode(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode())
        return f"{payload}.{_mac(key, payload)}"

    signed = token(turn)
    answer = turn.answer
    while len(signed) > MAX_TOKEN and answer:
        answer = answer[: len(answer) * 4 // 5].rstrip()
        signed = token(Turn(turn.question, answer, turn.shown))
    return signed if len(signed) <= MAX_TOKEN else token(Turn(turn.question, "", ()))


def verify(token: str, user_id: UUID, key: str, *, now: float | None = None) -> Turn | None:
    """The turn in `token` if this server signed it for `user_id` recently; else None."""
    if not key:
        return None
    payload, _, mac = token.partition(".")
    # Our tokens are ASCII; compare_digest refuses (raises on) anything else.
    if not token.isascii() or not hmac.compare_digest(mac, _mac(key, payload)):
        return None
    try:
        body: Any = json.loads(_decode(payload))
        issued, owner = int(body["t"]), str(body["u"])
        shown = body["s"]
        if not isinstance(shown, list) or not all(isinstance(s, str) for s in shown):
            return None
        turn = Turn(str(body["q"]), str(body["a"]), tuple(shown))
    except (ValueError, KeyError, TypeError):
        return None
    age = (time.time() if now is None else now) - issued
    if owner != str(user_id) or not 0 <= age <= MAX_AGE:
        return None
    return turn


def recheck(ctx: "ToolContext", turns: Sequence[Turn]) -> list[Turn]:
    """The last `MAX_TURNS` turns whose documents the user may all still see.

    A turn resting on no document (no answer, or a private one) carries no document content:
    its question stays. A turn resting on any document the user can't see now is dropped whole.
    """
    require_app_role(ctx.conn)
    recent = list(turns)[-MAX_TURNS:]
    wanted = sorted({s for t in recent for s in t.shown})
    with as_user(ctx.conn, ctx.user_id, ctx.groups):
        rows = ctx.conn.execute(
            "SELECT slug FROM document WHERE slug = ANY (%(slugs)s)", {"slugs": wanted}
        ).fetchall()
    visible = {r[0] for r in rows}
    return [
        t if t.shown else Turn(t.question, "", ())  # an answer resting on nothing isn't kept
        for t in recent
        if all(s in visible for s in t.shown)
    ]
