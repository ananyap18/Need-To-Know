"""Answer test: how well a model answers Acme questions through the real answer path.

Each question is asked as its persona: search under Row-Level Security, the model, then the
citation check. Grades:
- `answer` questions: the reply contains every expected fact and cites a relevant item.
- `none` and `hidden` questions: the reply is the fixed no-answer message (no made-up answers,
  and nothing about items the persona may not see).
Also reports how often the model's reply was valid JSON, and answer times. Reports go to
`evals/runs/` (git-ignored); the choice and its numbers go to MEMORY.md.
"""

import json
import random
import re
import statistics
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import psycopg
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ntk.acl.identity import as_user
from ntk.agent.loop import AgentResult, run_agent
from ntk.agent.tools import ToolContext
from ntk.answer.answer import Answer, Citation, answer, parse_reply
from ntk.answer.prompt import source_id
from ntk.evals.retrieval import RUNS_DIR
from ntk.ingest.embedding import Embedder
from ntk.llm.models import ChatModel, JsonSchema, Message, ModelError
from ntk.search.engine import APP_ROLE, HITS_SQL, Hit
from ntk.search.rerank import Reranker
from ntk.seed.org import REPO_ROOT

# A question whose model call fails (a local model timing out under load) is asked again after
# these waits, in seconds; then the run fails. A retry starts the question over, so it is graded
# on one clean attempt, never counted wrong for a timeout.
RETRY_WAITS = (30.0, 120.0)

QUESTIONS_FILE = REPO_ROOT / "evals" / "answers" / "questions.toml"
# The accuracy set (Chapter 6): the same kinds of question, many more of them, each with a topic.
ACCURACY_FILE = REPO_ROOT / "evals" / "accuracy" / "questions.toml"
Kind = Literal["answer", "none", "hidden"]


class AnswerQuestion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)
    id: str
    kind: Kind
    person: str = Field(alias="as")
    query: str
    relevant: tuple[str, ...] = ()
    expect: tuple[str, ...] = ()
    topic: str = ""  # what part of Acme it asks about (accuracy set only)

    @model_validator(mode="after")
    def _fits_kind(self) -> "AnswerQuestion":
        if self.kind == "answer" and not (self.relevant and self.expect):
            raise ValueError(f"{self.id}: answer questions need `relevant` and `expect`")
        if self.kind == "hidden" and not self.relevant:
            raise ValueError(f"{self.id}: hidden questions name the hidden items in `relevant`")
        if self.kind != "answer" and self.expect:
            raise ValueError(f"{self.id}: only answer questions have `expect`")
        return self


class AnswerSet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    questions: tuple[AnswerQuestion, ...]


def load_answer_questions(path: Path = QUESTIONS_FILE) -> AnswerSet:
    return AnswerSet.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))


def load_accuracy_questions(path: Path = ACCURACY_FILE) -> AnswerSet:
    found = load_answer_questions(path)
    if untagged := [q.id for q in found.questions if not q.topic]:
        raise ValueError(f"accuracy questions need a topic: {', '.join(untagged)}")
    return found


def format_sample(
    questions: Sequence[AnswerQuestion],
    texts: dict[str, str],
    size: int,
    seed: int = 0,
    topic: str | None = None,
) -> str:
    """A random sample of questions for a person to check by hand, each with the lines of its
    gold items that hold the expected facts. Reads the seed files, not the database: Acme only."""
    pool = [q for q in questions if topic is None or q.topic == topic]
    picked = random.Random(seed).sample(pool, min(size, len(pool)))  # noqa: S311 - not security
    out: list[str] = []
    for q in sorted(picked, key=lambda q: (q.topic, q.id)):
        out += [f"{q.id}  [{q.topic or '-'}, {q.kind}, as {q.person}]", f"  Q: {q.query}"]
        if q.kind == "none":
            out.append("  Expect: the no-answer message (nothing at Acme answers it)")
        elif q.kind == "hidden":
            out.append(f"  Expect: the no-answer message ({q.person} may not see: ")
            out[-1] += f"{', '.join(q.relevant)})"
        else:
            out.append(f"  Expect: {' | '.join(q.expect)}  (gold: {', '.join(q.relevant)})")
            shown = dict.fromkeys(
                found for fact in q.expect for found in lines_with(fact, q.relevant, texts)
            )
            out += [f"    {slug}: {line}" for slug, line in shown]
        out.append("")
    return "\n".join(out)


def find_fact(fact: str, text: str) -> int:
    """Where `fact` first appears in `text`, case aside, or -1. A fact never matches inside a
    longer number: "5" isn't found in "15", "2025" or "5.5", so a wrong figure can't pass."""
    pattern = r"(?<!\d)(?<!\d[.,])" + re.escape(fact.lower()) + r"(?![.,]?\d)"
    found = re.search(pattern, text.lower())
    return found.start() if found else -1


def lines_with(fact: str, slugs: Sequence[str], texts: dict[str, str]) -> list[tuple[str, str]]:
    """(slug, excerpt) of the first line in each item that holds `fact`."""
    found = []
    for slug in slugs:
        for line in texts.get(slug, "").splitlines():
            if (at := find_fact(fact, line)) >= 0:
                start = max(0, at - 70)  # keep the fact in view on long lines
                found.append((slug, ("..." if start else "") + line[start : start + 160].strip()))
                break  # the first line is enough to check it
    return found


@dataclass(frozen=True)
class Outcome:
    id: str
    kind: Kind
    ok: bool
    reason: str  # why it failed; empty when ok
    seconds: float
    valid_json: bool
    text: str


def grade(question: AnswerQuestion, result: Answer) -> tuple[bool, str]:
    if question.kind != "answer":
        return (not result.found, "" if not result.found else "answered instead of declining")
    if not result.found:
        return False, "no answer"
    missing = [fact for fact in question.expect if find_fact(fact, result.text) < 0]
    if missing:
        return False, f"missing {', '.join(missing)}"
    if not {c.slug for c in result.citations} & set(question.relevant):
        return False, "cites no relevant item"
    return True, ""


class _Recorder:
    """Wraps a model to keep its raw replies (to check they were valid JSON)."""

    def __init__(self, model: ChatModel) -> None:
        self.name = model.name
        self._model = model
        self.replies: list[str] = []

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        reply = self._model.complete(messages, schema=schema)
        self.replies.append(reply)
        return reply

    def stream(self, messages: Sequence[Message]) -> Any:
        return self._model.stream(messages)


@dataclass(frozen=True)
class ModelScore:
    model: str
    answered: float  # share of answer questions answered correctly with a relevant citation
    declined: float  # share of none and hidden questions declined
    hidden_safe: bool  # every hidden question declined
    valid_json: float  # share of model calls whose reply was valid JSON
    median_seconds: float
    p95_seconds: float
    outcomes: tuple[Outcome, ...]


@dataclass(frozen=True)
class Asked:
    question: AnswerQuestion
    result: Answer
    replies: tuple[str, ...]  # the model's raw replies for this question
    seconds: float
    given: frozenset[str] = frozenset()  # the source ids the model was shown (S1, S2, ...)


def ask_each(
    admin: psycopg.Connection[Any],
    users: dict[str, UUID],
    questions: Sequence[AnswerQuestion],
    model: ChatModel,
    *,
    embedder: Embedder,
    reranker: Reranker | None,
    pace: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
    agent: bool = False,
    retry_waits: Sequence[float] = RETRY_WAITS,
) -> list[Asked]:
    """Ask every question as its persona through the real answer path, under Row-Level Security.
    `admin` is the admin connection; it acts as the app role meanwhile and is left as admin.
    With `agent`, the agent answers instead (no HR: the set asks no pay questions), and its
    result is read back as an `Answer` (see `_from_agent`).

    `pace` is the least time in seconds from one question's start to the next, for free hosted
    tiers that allow few requests a minute; the wait isn't counted in the timings. A question
    whose model call fails is asked again after each of `retry_waits` before the error is raised.
    """
    recorder = _Recorder(model)
    asked = []
    previous: float | None = None
    admin.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(APP_ROLE)))
    try:
        for q in questions:
            if previous is not None and (wait := pace - (time.perf_counter() - previous)) > 0:
                sleep(wait)
            calls = len(recorder.replies)
            for backoff in (*retry_waits, None):
                started = previous = time.perf_counter()
                try:
                    result, given = _ask_one(admin, users, q, recorder, embedder, reranker, agent)
                    break
                except ModelError:
                    if backoff is None:
                        raise
                    del recorder.replies[calls:]  # the retry starts the question over
                    sleep(backoff)
            seconds = round(time.perf_counter() - started, 2)
            asked.append(Asked(q, result, tuple(recorder.replies[calls:]), seconds, given))
    finally:
        admin.execute("RESET ROLE")
    return asked


def _ask_one(
    admin: psycopg.Connection[Any],
    users: dict[str, UUID],
    q: AnswerQuestion,
    model: ChatModel,
    embedder: Embedder,
    reranker: Reranker | None,
    agent: bool,
) -> tuple[Answer, frozenset[str]]:
    """One question through the answer path (or the agent): its answer and the source ids shown."""
    if agent:
        ctx = ToolContext(admin, users[q.person], embedder, reranker)
        found = run_agent(ctx, q.query, model=model)
        return _from_agent(admin, users[q.person], found), frozenset(s.id for s in found.sources)
    result = answer(
        admin, users[q.person], q.query, embedder=embedder, model=model, reranker=reranker
    )
    return result, frozenset(source_id(i) for i in range(len(result.hits)))


def _from_agent(conn: psycopg.Connection[Any], user_id: UUID, found: AgentResult) -> Answer:
    """The agent's result as an `Answer`: the chunks of every document it was shown, in the
    order it saw them, read back under the user's identity, and its citations per chunk."""
    order = [c for s in found.sources for c in s.chunk_ids]
    with as_user(conn, user_id):
        rows = conn.execute(HITS_SQL, {"ids": order}).fetchall()
    by_id = {r[0]: Hit(r[0], r[1], r[2], r[3], r[4], r[5], r[6], 0.0) for r in rows}
    hits = tuple(by_id[c] for c in dict.fromkeys(order) if c in by_id)
    citations = tuple(
        Citation(s.id, c, s.slug, s.title, by_id[c].heading, by_id[c].line_start, by_id[c].line_end)
        for s in found.citations
        for c in s.chunk_ids
        if c in by_id
    )
    return Answer(found.text, citations, found.found, hits)


def percentiles(times: Sequence[float]) -> tuple[float, float]:
    """Median and 95th percentile, 0 for none."""
    ordered = sorted(times)
    if not ordered:
        return 0.0, 0.0
    p95 = ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]
    return round(statistics.median(ordered), 2), p95


def evaluate_answers(
    admin: psycopg.Connection[Any],
    users: dict[str, UUID],
    questions: AnswerSet,
    model: ChatModel,
    *,
    embedder: Embedder,
    reranker: Reranker | None,
    pace: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
) -> ModelScore:
    """Ask every question as its persona (see `ask_each`) and grade the replies."""
    asked = ask_each(
        admin,
        users,
        questions.questions,
        model,
        embedder=embedder,
        reranker=reranker,
        pace=pace,
        sleep=sleep,
    )
    outcomes = []
    for a in asked:
        ok, reason = grade(a.question, a.result)
        valid = all(parse_reply(r) is not None for r in a.replies)
        outcomes.append(
            Outcome(a.question.id, a.question.kind, ok, reason, a.seconds, valid, a.result.text)
        )
    answers = [o for o in outcomes if o.kind == "answer"]
    declines = [o for o in outcomes if o.kind != "answer"]
    replies = [r for a in asked for r in a.replies]
    median, p95 = percentiles([o.seconds for o in outcomes])
    return ModelScore(
        model=model.name,
        answered=round(sum(o.ok for o in answers) / max(len(answers), 1), 3),
        declined=round(sum(o.ok for o in declines) / max(len(declines), 1), 3),
        hidden_safe=all(o.ok for o in outcomes if o.kind == "hidden"),
        valid_json=round(
            sum(parse_reply(r) is not None for r in replies) / max(len(replies), 1), 3
        ),
        median_seconds=median,
        p95_seconds=p95,
        outcomes=tuple(outcomes),
    )


def format_table(scores: Sequence[ModelScore]) -> str:
    lines = [
        f"{'model':32} {'answered':>8} {'declined':>8} {'hidden ok':>9} {'json':>5} "
        f"{'median s':>8} {'p95 s':>6}"
    ]
    for s in scores:
        lines.append(
            f"{s.model:32} {s.answered:>8.2f} {s.declined:>8.2f} "
            f"{'yes' if s.hidden_safe else 'NO':>9} {s.valid_json:>5.2f} "
            f"{s.median_seconds:>8.1f} {s.p95_seconds:>6.1f}"
        )
    return "\n".join(lines)


def save_report(scores: Sequence[ModelScore], runs_dir: Path = RUNS_DIR) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"answers-{stamp}.json"
    path.write_text(json.dumps([asdict(s) for s in scores], indent=2) + "\n", encoding="utf-8")
    return path
