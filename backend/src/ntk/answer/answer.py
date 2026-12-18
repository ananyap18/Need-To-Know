"""Answer a question from the chunks a user may see, with checked citations.

1. Search as the user (Row-Level Security limits the hits).
2. Ask the model with only those hits as sources.
3. Parse its JSON. Keep only citations of sources it was given, then re-check under the user's
   identity that each cited chunk is visible. Drop citation markers that didn't survive.
4. If nothing usable is left, reply with `NO_ANSWER`: the same words whatever the reason, so a
   reply never hints that a hidden document exists.
5. Record the question, the chunks shown and the chunks cited in the audit log.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict, ValidationError

from ntk.acl.identity import as_user
from ntk.answer.prompt import SCHEMA, build_messages, source_id
from ntk.audit.log import record_answer
from ntk.ingest.embedding import Embedder
from ntk.llm.models import ChatModel
from ntk.search.engine import Hit, search
from ntk.search.rerank import Reranker

NO_ANSWER = "I couldn't find an answer to that in the documents available to you."
SOURCES = 8  # search hits given to the model

_MARKER = re.compile(r"\s*\[(S\d+)\]")


@dataclass(frozen=True)
class Citation:
    id: str  # the marker in the answer text, e.g. "S1"
    chunk_id: UUID
    slug: str
    title: str
    heading: str | None
    line_start: int
    line_end: int


@dataclass(frozen=True)
class Answer:
    text: str
    citations: tuple[Citation, ...]
    found: bool
    hits: tuple[Hit, ...]  # what the model was shown (for tracing and audit)


class _Reply(BaseModel):
    model_config = ConfigDict(extra="ignore")
    found: bool
    answer: str
    citations: list[str]


def parse_reply(raw: str) -> _Reply | None:
    """The model's JSON reply, or None if it isn't valid."""
    text = raw.strip()
    if text.startswith("```"):  # some models wrap JSON in a code fence despite instructions
        text = text.strip("`").removeprefix("json").strip()
    try:
        return _Reply.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError):
        return None


VISIBLE_SQL = "SELECT id FROM chunk WHERE id = ANY (%(ids)s)"


def check_citations(
    conn: psycopg.Connection[Any],
    user_id: UUID,
    raw: str,
    hits: Sequence[Hit],
) -> tuple[str, tuple[Citation, ...]] | None:
    """The answer text and its valid citations, or None if the reply can't be used."""
    reply = parse_reply(raw)
    if reply is None or not reply.found or not reply.answer.strip():
        return None
    given = {source_id(i): h for i, h in enumerate(hits)}
    cited = list(dict.fromkeys([*reply.citations, *_MARKER.findall(reply.answer)]))
    candidates = {c: given[c] for c in cited if c in given}
    if candidates:
        with as_user(conn, user_id):
            rows = conn.execute(
                VISIBLE_SQL, {"ids": [h.chunk_id for h in candidates.values()]}
            ).fetchall()
        visible = {r[0] for r in rows}
        candidates = {c: h for c, h in candidates.items() if h.chunk_id in visible}
    if not candidates:
        return None  # an answer must rest on at least one source the user may see
    text = _MARKER.sub(lambda m: m.group(0) if m.group(1) in candidates else "", reply.answer)
    citations = tuple(
        Citation(c, h.chunk_id, h.slug, h.title, h.heading, h.line_start, h.line_end)
        for c, h in candidates.items()
    )
    return text.strip(), citations


def answer(
    conn: psycopg.Connection[Any],
    user_id: UUID,
    question: str,
    *,
    embedder: Embedder,
    model: ChatModel,
    reranker: Reranker | None = None,
    sources: int = SOURCES,
) -> Answer:
    """Answer `question` for `user_id`. `conn` must act as the app role (search checks)."""
    hits = tuple(
        search(conn, user_id, question, embedder=embedder, reranker=reranker, limit=sources)
    )
    result = Answer(NO_ANSWER, (), False, hits)
    if hits:
        raw = model.complete(build_messages(question, hits), schema=SCHEMA)
        checked = check_citations(conn, user_id, raw, hits)
        if checked is not None:
            result = Answer(checked[0], checked[1], True, hits)
    record_answer(
        conn,
        user_id,
        question,
        model=model.name,
        shown=[h.chunk_id for h in hits],
        cited=[c.chunk_id for c in result.citations],
        found=result.found,
    )
    return result
