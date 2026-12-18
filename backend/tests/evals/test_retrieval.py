"""The retrieval evaluation: its question set is valid and its scoring is right (fake model)."""

from ntk.evals.retrieval import (
    Passage,
    Question,
    QuestionSet,
    evaluate,
    load_questions,
    rank_documents,
)
from ntk.ingest.embedding import FakeEmbedder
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
    score = evaluate(FakeEmbedder(), questions, corpus)
    assert score.model == "fake" and score.questions == 3
    assert (score.recall_at_5, score.recall_at_10) == (round(2 / 3, 3), round(2 / 3, 3))
    assert score.mrr_at_10 == round(2 / 3, 3)
    assert score.misses == ("c",)
