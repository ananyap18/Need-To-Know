"""Text embeddings: one interface, a real local model (fastembed) and a fake one for tests.

Tests never use a real model (CLAUDE.md rule 5): `FakeEmbedder` is deterministic, needs no
download, and still puts texts that share words close together, so search plumbing can be tested.
"""

import hashlib
import math
import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from ntk.seed.org import REPO_ROOT

# Where downloaded models live: the repo's git-ignored cache, or NTK_MODEL_CACHE (the API image
# sets it to a folder it fills at build time, so a host never downloads on wake).
MODEL_CACHE = Path(os.environ.get("NTK_MODEL_CACHE") or REPO_ROOT / ".cache" / "fastembed")
# Chosen by the retrieval test (D-025). The chunk.embedding column has this dimension.
DEFAULT_MODEL = "jinaai/jina-embeddings-v2-small-en"
DIMENSION = 512

Vector = list[float]


class Embedder(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]: ...

    def embed_query(self, text: str) -> Vector: ...


def _normalise(values: list[float]) -> Vector:
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


class FakeEmbedder:
    """Hashed bag of words: each word adds ±1 to a few fixed dimensions. Not a language model."""

    name = "fake"

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def _embed(self, text: str) -> Vector:
        values = [0.0] * self.dim
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            digest = hashlib.blake2b(word.encode(), digest_size=8).digest()
            for i in range(2):
                values[digest[2 * i] % self.dim] += 1.0 if digest[2 * i + 1] % 2 else -1.0
        return _normalise(values)

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> Vector:
        return self._embed(text)


class FastEmbedder:
    """A local ONNX model through fastembed. Downloads the model on first use (free, no account)."""

    def __init__(self, model: str, cache_dir: Path = MODEL_CACHE) -> None:
        from fastembed import TextEmbedding

        self.name = model
        self._model = TextEmbedding(model_name=model, cache_dir=str(cache_dir))
        self.dim = len(self.embed_query("dimension probe"))

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        return [[float(x) for x in v] for v in self._model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> Vector:
        return [float(x) for x in next(iter(self._model.query_embed(text)))]


class WrongDimension(ValueError):
    """The model's vectors don't fit the database column."""


def make_embedder(model: str = DEFAULT_MODEL) -> Embedder:
    """The embedder for `model`; "fake" gives the test embedder with the database's dimension."""
    embedder: Embedder = FakeEmbedder(DIMENSION) if model == "fake" else FastEmbedder(model)
    if embedder.dim != DIMENSION:
        raise WrongDimension(f"{model} makes {embedder.dim}-dimension vectors, not {DIMENSION}")
    return embedder


def to_pgvector(vector: Vector) -> str:
    """pgvector's text form, sent as a parameter and cast with `::vector`."""
    return "[" + ",".join(repr(float(v)) for v in vector) + "]"
