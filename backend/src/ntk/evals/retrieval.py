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
from ntk.search.engine import RERANK_DEPTH
from ntk.search.rerank import Reranker
from ntk.seed.items import ITEMS_DIR, Manifest
from ntk.seed.org import REPO_ROOT
from ntk.seed.rewrites import item_texts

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
    texts = item_texts(manifest, root)
    for item in manifest.items:
        body = texts[item.slug]
        for chunk in chunk_text(body, markdown=item.kind != "code"):
            found.append(Passage(item.slug, passage_text(item.title, chunk.text)))
    return found


def _cosine(a: Vector, b: Vector) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1.0)


def rank_chunks(query: Vector, corpus: Sequence[tuple[str, Vector]]) -> list[tuple[int, float]]:
    """(chunk index, cosine) for every chunk, best first."""
    scored = [(i, _cosine(query, vector)) for i, (_, vector) in enumerate(corpus)]
    return sorted(scored, key=lambda pair: (-pair[1], pair[0]))


def documents_by_best_chunk(slugs: Sequence[str], scores: Sequence[float]) -> list[str]:
    """Document slugs, best first: each document ranks by its best-scoring chunk."""
    best: dict[str, float] = {}
    for slug, score in zip(slugs, scores, strict=True):
        if slug not in best or score > best[slug]:
            best[slug] = score
    return sorted(best, key=lambda s: (-best[s], s))


def rank_documents(query: Vector, corpus: Sequence[tuple[str, Vector]]) -> list[str]:
    """Document slugs, best first, by cosine similarity of their best chunk."""
    return documents_by_best_chunk(
        [slug for slug, _ in corpus], [_cosine(query, v) for _, v in corpus]
    )


def reranked_documents(
    reranker: Reranker,
    query: str,
    ranked_chunks: Sequence[tuple[int, float]],
    corpus: Sequence[Passage],
    depth: int = RERANK_DEPTH,
) -> list[str]:
    """Documents ranked by the reranker's scores of the top `depth` chunks, then the rest."""
    top = [i for i, _ in ranked_chunks[:depth]]
    scores = reranker.score(query, [corpus[i].text for i in top])
    first = documents_by_best_chunk([corpus[i].slug for i in top], scores)
    rest = [corpus[i].slug for i, _ in ranked_chunks[depth:]]
    return first + [slug for slug in dict.fromkeys(rest) if slug not in first]


@dataclass(frozen=True)
class Score:
    model: str
    dim: int
    questions: int
    recall_at_5: float
    recall_at_10: float
    mrr_at_10: float
    embed_seconds: float  # embedding the whole corpus
    misses: tuple[str, ...]  # question ids with nothing relevant in the top 10
    rerank_seconds: float = 0.0  # reranking, over all questions


def _score(
    label: str,
    dim: int,
    questions: QuestionSet,
    rankings: Sequence[Sequence[str]],
    embed_seconds: float,
    rerank_seconds: float = 0.0,
) -> Score:
    hits5 = hits10 = 0
    reciprocal = 0.0
    misses = []
    for q, ranking in zip(questions.questions, rankings, strict=True):
        top = list(ranking[:10])
        first = min((top.index(s) + 1 for s in q.relevant if s in top), default=None)
        hits5 += first is not None and first <= 5
        hits10 += first is not None
        reciprocal += 1 / first if first else 0.0
        if first is None:
            misses.append(q.id)
    n = len(questions.questions)
    return Score(
        model=label,
        dim=dim,
        questions=n,
        recall_at_5=round(hits5 / n, 3),
        recall_at_10=round(hits10 / n, 3),
        mrr_at_10=round(reciprocal / n, 3),
        embed_seconds=round(embed_seconds, 2),
        misses=tuple(misses),
        rerank_seconds=round(rerank_seconds, 2),
    )


def evaluate(
    embedder: Embedder,
    questions: QuestionSet,
    corpus: list[Passage],
    rerankers: Sequence[Reranker] = (),
) -> list[Score]:
    """Score the embedder alone, then the embedder followed by each reranker."""
    started = time.perf_counter()
    vectors = embedder.embed_documents([p.text for p in corpus])
    embed_seconds = time.perf_counter() - started
    indexed = [(p.slug, v) for p, v in zip(corpus, vectors, strict=True)]
    chunk_rankings = [
        rank_chunks(embedder.embed_query(q.query), indexed) for q in questions.questions
    ]
    slugs = [p.slug for p in corpus]
    plain = [
        documents_by_best_chunk([slugs[i] for i, _ in r], [s for _, s in r]) for r in chunk_rankings
    ]
    scores = [_score(embedder.name, embedder.dim, questions, plain, embed_seconds)]
    for reranker in rerankers:
        started = time.perf_counter()
        reranked = [
            reranked_documents(reranker, q.query, r, corpus)
            for q, r in zip(questions.questions, chunk_rankings, strict=True)
        ]
        label = f"{embedder.name} + {reranker.name}"
        took = time.perf_counter() - started
        scores.append(_score(label, embedder.dim, questions, reranked, embed_seconds, took))
    return scores


def save_report(scores: list[Score], passages_count: int, runs_dir: Path = RUNS_DIR) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"retrieval-{stamp}.json"
    report = {"passages": passages_count, "scores": [asdict(s) for s in scores]}
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def format_table(scores: list[Score]) -> str:
    lines = [
        f"{'model':75} {'dim':>4} {'R@5':>5} {'R@10':>5} {'MRR':>5} {'embed s':>8} {'rerank s':>8}"
    ]
    for s in scores:
        lines.append(
            f"{s.model:75} {s.dim:>4} {s.recall_at_5:>5.2f} {s.recall_at_10:>5.2f} "
            f"{s.mrr_at_10:>5.2f} {s.embed_seconds:>8.1f} {s.rerank_seconds:>8.1f}"
        )
    return "\n".join(lines)
