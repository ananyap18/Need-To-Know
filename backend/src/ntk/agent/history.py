"""Chat history for follow-up questions, re-checked against current access every turn (D-052).

A `Turn` is what a later question may build on: the question, the answer, and the chunks the
answer cited. NeedToKnow stores none of it: the server signs each turn (`sign`) and the client
sends the tokens back with its next question (`verify`), so only turns this server produced,
for this user, recently, come back.

Every turn, `recheck` keeps an earlier answer only if the user may still see every chunk it
cited, under their current identity and token groups: when access is revoked, answers built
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

if TYPE_CHECKING:
    from ntk.agent.tools import ToolContext

MAX_TURNS = 6  # earlier turns a question may build on
MAX_AGE = 12 * 3600  # seconds a signed turn stays usable


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str  # "" when there was no answer, or it came from a private tool
    cited: tuple[UUID, ...]  # the chunks the answer cited: all must still be visible


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key: str, payload: str) -> str:
    return _encode(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest())


def sign(turn: Turn, user_id: UUID, key: str, *, now: float | None = None) -> str:
    """A token for the client to send back: the turn, bound to `user_id`, signed with `key`."""
    if not key:
        raise ValueError("NTK_HISTORY_KEY is not set: add it to .env (see .env.example)")
    body = {
        "u": str(user_id),
        "t": int(time.time() if now is None else now),
        "q": turn.question,
        "a": turn.answer,
        "c": [str(c) for c in turn.cited],
    }
    payload = _encode(json.dumps(body, separators=(",", ":")).encode())
    return f"{payload}.{_mac(key, payload)}"


def verify(token: str, user_id: UUID, key: str, *, now: float | None = None) -> Turn | None:
    """The turn in `token` if this server signed it for `user_id` recently; else None."""
    if not key:
        return None
    payload, _, mac = token.partition(".")
    if not hmac.compare_digest(mac, _mac(key, payload)):
        return None
    try:
        body: Any = json.loads(_decode(payload))
        issued, owner = int(body["t"]), str(body["u"])
        turn = Turn(str(body["q"]), str(body["a"]), tuple(UUID(c) for c in body["c"]))
    except (ValueError, KeyError, TypeError):
        return None
    age = (time.time() if now is None else now) - issued
    if owner != str(user_id) or not 0 <= age <= MAX_AGE:
        return None
    return turn


def recheck(ctx: "ToolContext", turns: Sequence[Turn]) -> list[Turn]:
    """The last `MAX_TURNS` turns whose cited chunks the user may all still see.

    A turn that cited nothing (no answer, or a private one) carries no document content: its
    question stays. A turn with any cited chunk the user can't see now is dropped whole.
    """
    recent = list(turns)[-MAX_TURNS:]
    wanted = sorted({c for t in recent for c in t.cited}, key=str)
    with as_user(ctx.conn, ctx.user_id, ctx.groups):
        rows = ctx.conn.execute(
            "SELECT id FROM chunk WHERE id = ANY (%(ids)s)", {"ids": wanted}
        ).fetchall()
    visible = {r[0] for r in rows}
    return [
        t if t.cited else Turn(t.question, "", ())  # an answer resting on nothing isn't kept
        for t in recent
        if all(c in visible for c in t.cited)
    ]
