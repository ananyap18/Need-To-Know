"""The fake embedder used by every test: deterministic, normalised, and roughly meaningful."""

import math

from ntk.ingest.embedding import FakeEmbedder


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
