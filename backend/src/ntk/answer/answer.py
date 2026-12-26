"""Answer a question from the chunks a user may see, with checked citations.

1. Search as the user (Row-Level Security limits the hits).
2. Ask the model with only those hits as sources.
3. Parse its JSON. Keep only citations of sources it was given, then re-check under the user's
   identity that each cited chunk is visible. Drop citation markers that didn't survive.
4. If nothing usable is left, reply with `NO_ANSWER`: the same words whatever the reason, so a
   reply never hints that a hidden document exists.
5. Record the question, the chunks shown and the chunks cited in the audit log, and trace each
   step (ids and timings only; see ntk.tracing).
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
from ntk.answer.links import keep_known_links
from ntk.answer.prompt import SCHEMA, build_messages, source_id
from ntk.audit.log import record_answer
from ntk.ingest.embedding import Embedder
from ntk.llm.models import ChatModel
from ntk.search.engine import Hit, search
from ntk.search.rerank import Reranker
from ntk.tracing import tracer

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
    groups: Sequence[str] | None = None,
) -> tuple[str, tuple[Citation, ...]] | None:
    """The answer text and its valid citations, or None if the reply can't be used."""
    reply = parse_reply(raw)
    if reply is None or not reply.found or not reply.answer.strip():
        return None
    given = {source_id(i): h for i, h in enumerate(hits)}
    cited = list(dict.fromkeys([*reply.citations, *_MARKER.findall(reply.answer)]))
    candidates = {c: given[c] for c in cited if c in given}
    if candidates:
        with as_user(conn, user_id, groups):
            rows = conn.execute(
                VISIBLE_SQL, {"ids": [h.chunk_id for h in candidates.values()]}
            ).fetchall()
        visible = {r[0] for r in rows}
        candidates = {c: h for c, h in candidates.items() if h.chunk_id in visible}
    if not candidates:
        return None  # an answer must rest on at least one source the user may see
    text = _MARKER.sub(lambda m: m.group(0) if m.group(1) in candidates else "", reply.answer)
    text = keep_known_links(text, (h.text for h in hits))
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
    groups: Sequence[str] | None = None,
    acted_by: str | None = None,
) -> Answer:
    """Answer `question` for `user_id`. `conn` must act as the app role (search checks).

    `groups` narrows the user's groups to those their token lists (see `as_user`). `acted_by`
    is the real signed-in username when the question runs as someone else (the demo's "view
    as"); it is only written to the audit log.
    """
    with tracer.start_as_current_span("answer") as span:
        span.set_attribute("ntk.user_id", str(user_id))
        with tracer.start_as_current_span("search") as step:
            hits = tuple(
                search(
                    conn,
                    user_id,
                    question,
                    embedder=embedder,
                    reranker=reranker,
                    limit=sources,
                    groups=groups,
                )
            )
            step.set_attribute("ntk.chunks.shown", [str(h.chunk_id) for h in hits])
            step.set_attribute("ntk.reranked", reranker is not None)
        result = Answer(NO_ANSWER, (), False, hits)
        if hits:
            with tracer.start_as_current_span("model") as step:
                step.set_attribute("ntk.model", model.name)
                raw = model.complete(build_messages(question, hits), schema=SCHEMA)
                step.set_attribute("ntk.reply.chars", len(raw))
            with tracer.start_as_current_span("citations") as step:
                checked = check_citations(conn, user_id, raw, hits, groups)
                step.set_attribute("ntk.reply.usable", checked is not None)
            if checked is not None:
                result = Answer(checked[0], checked[1], True, hits)
        span.set_attribute("ntk.chunks.cited", [str(c.chunk_id) for c in result.citations])
        span.set_attribute("ntk.found", result.found)
        record_answer(
            conn,
            user_id,
            question,
            model=model.name,
            shown=[h.chunk_id for h in hits],
            cited=[c.chunk_id for c in result.citations],
            found=result.found,
            groups=groups,
            acted_by=acted_by,
        )
        return result
