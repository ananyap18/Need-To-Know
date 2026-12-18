"""The fake embedder used by every test: deterministic, normalised, and roughly meaningful."""

import math

import pytest

from ntk.ingest.embedding import (
    DIMENSION,
    FakeEmbedder,
    WrongDimension,
    make_embedder,
    to_pgvector,
)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_vectors_are_deterministic_unit_length_and_sized() -> None:
    fake = FakeEmbedder(dim=32)
    [a] = fake.embed_documents(["Postgres failover runbook"])
    assert a == fake.embed_query("Postgres failover runbook")
    assert len(a) == fake.dim == 32
    assert math.isclose(math.sqrt(sum(x * x for x in a)), 1.0)


def test_texts_sharing_words_are_closer_than_unrelated_ones() -> None:
    fake = FakeEmbedder()
    query = fake.embed_query("postgres failover")
    near, far = fake.embed_documents(["steps for postgres failover", "parental leave policy"])
    assert _cosine(query, near) > _cosine(query, far)


def test_empty_text_gives_a_zero_vector_without_error() -> None:
    assert FakeEmbedder(dim=8).embed_query("") == [0.0] * 8


def test_the_fake_model_fits_the_database_column() -> None:
    embedder = make_embedder("fake")
    assert embedder.dim == DIMENSION == len(embedder.embed_query("hello"))


def test_a_model_of_another_dimension_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    # Stands in for a real model with 64-dimension vectors; no model is loaded.
    monkeypatch.setattr("ntk.ingest.embedding.FastEmbedder", lambda model: FakeEmbedder(64))
    with pytest.raises(WrongDimension, match="some/model makes 64-dimension vectors, not 512"):
        make_embedder("some/model")


def test_vectors_are_sent_in_pgvector_text_form() -> None:
    assert to_pgvector([1.0, -0.5, 0.25]) == "[1.0,-0.5,0.25]"
