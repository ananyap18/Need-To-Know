"""Retrieval test: how well does an embedding model rank the items that answer each question?

Ignores permissions on purpose: it measures ranking quality over all of Acme's chunks. Reports go
to `evals/runs/` (git-ignored); the decision and its numbers are recorded in MEMORY.md.
"""

import json
import math
import time
import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from ntk.ingest.chunking import chunk_text
from ntk.ingest.embedding import Embedder, Vector
from ntk.ingest.store import passage_text
from ntk.seed.items import ITEMS_DIR, Manifest
from ntk.seed.org import REPO_ROOT

QUESTIONS_FILE = REPO_ROOT / "evals" / "retrieval" / "questions.toml"
RUNS_DIR = REPO_ROOT / "evals" / "runs"


class Question(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str
    query: str
    relevant: tuple[str, ...] = Field(min_length=1)


class QuestionSet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    questions: tuple[Question, ...]


def load_questions(path: Path = QUESTIONS_FILE) -> QuestionSet:
    return QuestionSet.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Passage:
    slug: str
    text: str  # what gets embedded: the document title, then the chunk


def passages(manifest: Manifest, root: Path = ITEMS_DIR) -> list[Passage]:
    found = []
    for item in manifest.items:
        body = (root / item.file).read_text(encoding="utf-8")
        for chunk in chunk_text(body, markdown=item.kind != "code"):
            found.append(Passage(item.slug, passage_text(item.title, chunk.text)))
    return found


def _cosine(a: Vector, b: Vector) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1.0)


def rank_documents(query: Vector, corpus: Sequence[tuple[str, Vector]]) -> list[str]:
    """Document slugs, best first: each document ranks by its best-matching chunk."""
    best: dict[str, float] = {}
    for slug, vector in corpus:
        score = _cosine(query, vector)
        if score > best.get(slug, -2.0):
            best[slug] = score
    return sorted(best, key=lambda s: (-best[s], s))


@dataclass(frozen=True)
class Score:
    model: str
    dim: int
    questions: int
    recall_at_5: float
    recall_at_10: float
    mrr_at_10: float
    embed_seconds: float
    misses: tuple[str, ...]  # question ids with nothing relevant in the top 10


def evaluate(embedder: Embedder, questions: QuestionSet, corpus: list[Passage]) -> Score:
    started = time.perf_counter()
    vectors = embedder.embed_documents([p.text for p in corpus])
    embed_seconds = time.perf_counter() - started
    indexed = [(p.slug, v) for p, v in zip(corpus, vectors, strict=True)]
    hits5 = hits10 = 0
    reciprocal = 0.0
    misses = []
    for q in questions.questions:
        ranking = rank_documents(embedder.embed_query(q.query), indexed)[:10]
        ranks = [ranking.index(s) + 1 for s in q.relevant if s in ranking]
        first = min(ranks, default=None)
        hits5 += first is not None and first <= 5
        hits10 += first is not None
        reciprocal += 1 / first if first else 0.0
        if first is None:
            misses.append(q.id)
    n = len(questions.questions)
    return Score(
        model=embedder.name,
        dim=embedder.dim,
        questions=n,
        recall_at_5=round(hits5 / n, 3),
        recall_at_10=round(hits10 / n, 3),
        mrr_at_10=round(reciprocal / n, 3),
        embed_seconds=round(embed_seconds, 2),
        misses=tuple(misses),
    )


def save_report(scores: list[Score], passages_count: int, runs_dir: Path = RUNS_DIR) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"retrieval-{stamp}.json"
    report = {"passages": passages_count, "scores": [asdict(s) for s in scores]}
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def format_table(scores: list[Score]) -> str:
    lines = [f"{'model':45} {'dim':>4} {'R@5':>5} {'R@10':>5} {'MRR':>5} {'embed s':>8}"]
    for s in scores:
        lines.append(
            f"{s.model:45} {s.dim:>4} {s.recall_at_5:>5.2f} {s.recall_at_10:>5.2f} "
            f"{s.mrr_at_10:>5.2f} {s.embed_seconds:>8.1f}"
        )
    return "\n".join(lines)
