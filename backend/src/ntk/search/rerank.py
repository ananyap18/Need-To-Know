"""Rerankers: re-score the top candidates by reading each one together with the query.

A cross-encoder sees query and passage at once, so it can judge relevance better than
comparing two separate embeddings, at the cost of one model call per candidate. Whether it
earns its place is decided by the retrieval test (`ntk eval retrieval --rerank ...`).
Rerankers only ever see candidates the user may already see.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from ntk.ingest.embedding import MODEL_CACHE

# Chosen by the retrieval test (D-028): best ranking gain for its cost.
DEFAULT_RERANKER = "Xenova/ms-marco-MiniLM-L-6-v2"


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """A relevance score per text, higher is better."""
        ...


class FakeReranker:
    """Share of the query's words that appear in the text. For tests; not a language model."""

    name = "fake-reranker"

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        words = set(re.findall(r"[a-z0-9]+", query.lower()))
        if not words:
            return [0.0 for _ in texts]
        return [len(words & set(re.findall(r"[a-z0-9]+", t.lower()))) / len(words) for t in texts]


class FastReranker:
    """A local ONNX cross-encoder through fastembed. Downloads the model on first use."""

    def __init__(self, model: str, cache_dir: Path = MODEL_CACHE) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self.name = model
        self._model = TextCrossEncoder(model_name=model, cache_dir=str(cache_dir))

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, list(texts))]


def make_reranker(spec: str = DEFAULT_RERANKER) -> Reranker | None:
    """A fastembed cross-encoder by name, "fake" for tests, or "none" to rank without one."""
    if spec == "none":
        return None
    return FakeReranker() if spec == "fake" else FastReranker(spec)
