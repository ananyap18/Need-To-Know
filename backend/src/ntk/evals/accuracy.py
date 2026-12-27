"""Accuracy eval: search and answer quality over the accuracy set, through the real answer path.

Each question is asked as its persona (search under Row-Level Security, the model, the citation
check), then scored with deterministic checks:
- search: for answer questions, a gold item is among the top 5 items the search returned (with
  the agent: among the first 5 documents it was shown);
- correct: answer questions are answered with every expected fact and a gold citation; none and
  hidden questions get the no-answer message;
- grounded: every expected fact and every number in an answer appears in the chunks it cites;
- citations valid: the model cited only sources it was shown (the answer path drops the rest,
  so this measures the model, not what the user sees);
- leaks: a hidden question's gold item was searched, shown or cited. RLS makes this impossible,
  so it must stay 0.
Model-graded checks of correctness and groundedness come later (the judge). Reports go to
`evals/runs/`; the committed ones per release go to `evals/reports/`.
"""

import json
import re
from collections import defaultdict
from collections.abc import Sequence, Set
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from ntk.answer.answer import _MARKER, Answer, parse_reply
from ntk.evals.answers import AnswerQuestion, Asked, grade, percentiles
from ntk.evals.retrieval import RUNS_DIR

TOP = 5  # the search metric: is a gold item among the first TOP items found
_NUMBER = re.compile(r"\d[\d,.]*\d|\d")


@dataclass(frozen=True)
class Graded:
    id: str
    topic: str
    kind: str
    correct: bool
    reason: str  # why it isn't correct; empty when it is
    search_hit: bool | None  # answer questions only
    grounded: bool | None  # answered replies only
    citations_valid: bool | None  # answered replies only
    leaked: bool
    seconds: float
    text: str
    cited: tuple[tuple[str, int, int], ...] = ()  # (slug, first line, last line) per citation


def top_items(result: Answer, top: int = TOP) -> list[str]:
    """The first `top` distinct items among the hits, in search order."""
    return list(dict.fromkeys(h.slug for h in result.hits))[:top]


def grounded(question: AnswerQuestion, result: Answer) -> bool:
    """Every expected fact and every number in the answer appears in the chunks it cites."""
    cited = {c.chunk_id for c in result.citations}
    support = " ".join(h.text for h in result.hits if h.chunk_id in cited).lower()
    text = _MARKER.sub("", result.text)
    facts = [f.lower() for f in question.expect] + _NUMBER.findall(text)
    return bool(cited) and all(f in support for f in facts)


def citations_valid(replies: Sequence[str], given: Set[str]) -> bool:
    """Every source the model cited, in its list or as a marker, is one it was given."""
    for raw in replies:
        reply = parse_reply(raw)
        if reply is None:
            continue
        if not {*reply.citations, *_MARKER.findall(reply.answer)} <= given:
            return False
    return True


def grade_asked(asked: Asked) -> Graded:
    q, result = asked.question, asked.result
    correct, reason = grade(q, result)
    gold = set(q.relevant)
    seen = {h.slug for h in result.hits} | {c.slug for c in result.citations}
    return Graded(
        id=q.id,
        topic=q.topic,
        kind=q.kind,
        correct=correct,
        reason=reason,
        search_hit=bool(gold & set(top_items(result))) if q.kind == "answer" else None,
        grounded=grounded(q, result) if result.found and q.kind == "answer" else None,
        citations_valid=citations_valid(asked.replies, asked.given) if result.found else None,
        leaked=q.kind == "hidden" and bool(gold & seen),
        seconds=asked.seconds,
        text=result.text,
        cited=tuple((c.slug, c.line_start, c.line_end) for c in result.citations),
    )


def _share(values: Sequence[bool | None]) -> float | None:
    counted = [v for v in values if v is not None]
    return round(sum(counted) / len(counted), 3) if counted else None


@dataclass(frozen=True)
class AccuracyScore:
    model: str
    questions: int
    search_top5: float | None  # answer questions with a gold item in the top 5
    answered: float | None  # answer questions answered correctly
    declined: float | None  # none and hidden questions declined
    grounded: float | None  # of answers given to answer questions
    citations_valid: float | None  # of answers given
    leaks: int  # hidden questions whose gold item was found; must be 0
    median_seconds: float
    p95_seconds: float
    by_topic: dict[str, float]  # share correct per topic
    graded: tuple[Graded, ...]


def score(model: str, graded: Sequence[Graded]) -> AccuracyScore:
    answers = [g for g in graded if g.kind == "answer"]
    topics: dict[str, list[bool]] = defaultdict(list)
    for g in graded:
        topics[g.topic].append(g.correct)
    median, p95 = percentiles([g.seconds for g in graded])
    return AccuracyScore(
        model=model,
        questions=len(graded),
        search_top5=_share([g.search_hit for g in answers]),
        answered=_share([g.correct for g in answers]),
        declined=_share([g.correct for g in graded if g.kind != "answer"]),
        grounded=_share([g.grounded for g in answers]),
        citations_valid=_share([g.citations_valid for g in graded]),
        leaks=sum(g.leaked for g in graded),
        median_seconds=median,
        p95_seconds=p95,
        by_topic={t: round(sum(v) / len(v), 3) for t, v in sorted(topics.items())},
        graded=tuple(graded),
    )


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.0%}"


def format_markdown(scores: Sequence[AccuracyScore]) -> str:
    """The report as Markdown: one row per model, then correctness per topic."""
    lines = [
        "| Model | Questions | Search top 5 | Answered | Declined | Grounded "
        "| Citations valid | Leaks | Median s |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in scores:
        lines.append(
            f"| {s.model} | {s.questions} | {_pct(s.search_top5)} | {_pct(s.answered)} "
            f"| {_pct(s.declined)} | {_pct(s.grounded)} | {_pct(s.citations_valid)} "
            f"| {s.leaks} | {s.median_seconds:.1f} |"
        )
    topics = sorted({t for s in scores for t in s.by_topic})
    lines += ["", "| Topic | " + " | ".join(s.model for s in scores) + " |"]
    lines.append("|---|" + "---|" * len(scores))
    for t in topics:
        lines.append(f"| {t} | " + " | ".join(_pct(s.by_topic.get(t)) for s in scores) + " |")
    return "\n".join(lines) + "\n"


def save_report(
    scores: Sequence[AccuracyScore], runs_dir: Path = RUNS_DIR, prefix: str = "accuracy"
) -> Path:
    """Write the JSON (every question) and the Markdown summary; returns the JSON path.
    Runs through the agent use the prefix `accuracy-agent`, so each mode is published."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"{prefix}-{stamp}.json"
    path.write_text(json.dumps([asdict(s) for s in scores], indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(format_markdown(scores), encoding="utf-8")
    return path
