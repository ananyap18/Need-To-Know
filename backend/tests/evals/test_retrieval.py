"""The retrieval evaluation: its question set is valid and its scoring is right (fake model)."""

from ntk.evals.retrieval import (
    Passage,
    Question,
    QuestionSet,
    evaluate,
    load_questions,
    rank_documents,
    reranked_documents,
)
from ntk.ingest.embedding import FakeEmbedder
from ntk.search.rerank import FakeReranker, make_reranker
from ntk.seed.items import load_manifest


def test_every_question_points_at_existing_items() -> None:
    questions = load_questions().questions
    slugs = {i.slug for i in load_manifest().items}
    assert len(questions) >= 30
    assert len({q.id for q in questions}) == len(questions)
    for q in questions:
        assert set(q.relevant) <= slugs, q.id


def test_a_document_ranks_by_its_best_chunk() -> None:
    corpus = [("a", [1.0, 0.0]), ("b", [0.6, 0.8]), ("a", [0.0, 1.0]), ("c", [-1.0, 0.0])]
    assert rank_documents([0.0, 1.0], corpus) == ["a", "b", "c"]


def test_scores_reward_ranking_the_relevant_item_first() -> None:
    corpus = [
        Passage("pto", "paid time off days per year"),
        Passage("travel", "hotel limits when travelling"),
        Passage("laptop", "report a stolen laptop to security"),
    ]
    questions = QuestionSet(
        questions=(
            Question(id="a", query="paid time off days", relevant=("pto",)),
            Question(id="b", query="stolen laptop", relevant=("laptop",)),
            Question(id="c", query="unrelated words entirely", relevant=("nothing-here",)),
        )
    )
    (score,) = evaluate(FakeEmbedder(), questions, corpus)
    assert score.model == "fake" and score.questions == 3
    assert (score.recall_at_5, score.recall_at_10) == (round(2 / 3, 3), round(2 / 3, 3))
    assert score.mrr_at_10 == round(2 / 3, 3)
    assert score.misses == ("c",)


def test_a_reranker_reorders_only_the_top_candidates() -> None:
    corpus = [
        Passage("a", "holiday rules"),
        Passage("b", "carry over unused holiday days"),
        Passage("c", "unused days"),
        Passage("d", "carry over unused holiday days into next year"),
    ]
    # The embedder's order, with d outside the reranked depth of 3.
    ranked = [(0, 0.9), (1, 0.8), (2, 0.7), (3, 0.1)]
    query = "carry over unused holiday days"
    # c shares two query words, a one; d stays last because it was never reranked.
    assert reranked_documents(FakeReranker(), query, ranked, corpus, depth=3) == [
        "b",
        "c",
        "a",
        "d",
    ]


def test_evaluate_scores_the_embedder_then_each_reranker() -> None:
    corpus = [Passage("pto", "paid time off days per year"), Passage("x", "paid parking")]
    questions = QuestionSet(questions=(Question(id="a", query="paid time off", relevant=("pto",)),))
    plain, reranked = evaluate(FakeEmbedder(), questions, corpus, [FakeReranker()])
    assert (plain.model, reranked.model) == ("fake", "fake + fake-reranker")
    assert reranked.recall_at_5 == 1.0 and reranked.rerank_seconds >= 0


def test_the_fake_reranker_scores_shared_words() -> None:
    assert FakeReranker().score("Unused holiday", ["holiday", "nothing", ""]) == [0.5, 0.0, 0.0]
    assert FakeReranker().score("!!", ["anything"]) == [0.0]


def test_reranker_specs() -> None:
    assert make_reranker("none") is None
    reranker = make_reranker("fake")
    assert reranker is not None and reranker.name == "fake-reranker"
