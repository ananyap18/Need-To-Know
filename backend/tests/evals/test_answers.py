"""The answer test: its questions match Acme and the matrix, and its grading is right."""

import json
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

import pytest

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.answer.answer import NO_ANSWER, Answer, Citation
from ntk.evals.answers import (
    AnswerQuestion,
    evaluate_answers,
    format_sample,
    format_table,
    grade,
    load_accuracy_questions,
    load_answer_questions,
)
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel, Message
from ntk.search.rerank import FakeReranker
from ntk.seed.rewrites import item_texts
from tests.builders import Conn

QUESTIONS = load_answer_questions().questions
ACCURACY = load_accuracy_questions().questions


def test_questions_are_unique_and_cover_every_kind() -> None:
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    kinds = [q.kind for q in QUESTIONS]
    assert kinds.count("answer") >= 15 and kinds.count("none") >= 3 and kinds.count("hidden") >= 3


def test_accuracy_questions_are_unique_and_cover_acme() -> None:
    assert len({q.id for q in ACCURACY}) == len(ACCURACY) >= 150
    kinds = Counter(q.kind for q in ACCURACY)
    assert kinds["answer"] >= 120 and kinds["hidden"] >= 30 and kinds["none"] >= 10
    topics = {q.topic for q in ACCURACY}
    assert len(topics) >= 12 and "multi-hop" in topics
    assert {q.person for q in ACCURACY} == set(PERSONAS)  # every persona asks something
    assert any(len(q.relevant) > 1 for q in ACCURACY if q.kind == "answer")


@pytest.mark.parametrize(
    "question",
    [pytest.param(q, id=f"answers-{q.id}") for q in QUESTIONS]
    + [pytest.param(q, id=f"accuracy-{q.id}") for q in ACCURACY],
)
def test_each_question_fits_the_matrix(matrix: Matrix, question: AnswerQuestion) -> None:
    allowed = matrix.allowed(question.person)
    if question.kind == "answer":
        assert set(question.relevant) <= allowed
        all_texts = item_texts(matrix.manifest)
        texts = [all_texts[s].lower() for s in question.relevant]
        for fact in question.expect:
            assert any(fact.lower() in t for t in texts), fact
    if question.kind == "hidden":
        assert not set(question.relevant) & allowed  # the persona really can't see it


def _answer(text: str, slugs: Sequence[str], found: bool = True) -> Answer:
    cites = tuple(Citation(f"S{i}", uuid4(), s, s, None, 1, 1) for i, s in enumerate(slugs, 1))
    return Answer(text, cites, found, ())


def test_grading() -> None:
    q = AnswerQuestion.model_validate(
        {
            "id": "x",
            "kind": "answer",
            "as": "bob",
            "query": "?",
            "relevant": ["a"],
            "expect": ["1 April", "5%"],
        }
    )
    assert grade(q, _answer("On 1 april, 5% [S1].", ["a"])) == (True, "")
    assert grade(q, _answer("On 1 April [S1].", ["a"])) == (False, "missing 5%")
    assert grade(q, _answer("On 1 April, 5% [S1].", ["b"])) == (False, "cites no relevant item")
    assert grade(q, _answer(NO_ANSWER, [], found=False)) == (False, "no answer")
    # a figure inside a longer number is a different figure
    assert grade(q, _answer("On 11 April, 15% [S1].", ["a"]))[0] is False
    assert grade(q, _answer("On 1 April, 5.5% [S1].", ["a"])) == (False, "missing 5%")
    days = q.model_copy(update={"expect": ("5",)})
    assert grade(days, _answer("Within 5 working days [S1].", ["a"])) == (True, "")
    assert grade(days, _answer("Within 5. [S1]", ["a"])) == (True, "")  # ends a sentence
    assert grade(days, _answer("Reviewed 2025-07-29, within 15 days [S1].", ["a"]))[0] is False
    hidden = AnswerQuestion.model_validate(
        {"id": "h", "kind": "hidden", "as": "bob", "query": "?", "relevant": ["a"]}
    )
    assert grade(hidden, _answer(NO_ANSWER, [], found=False)) == (True, "")
    assert grade(hidden, _answer("Yes [S1].", ["c"])) == (False, "answered instead of declining")


def test_questions_must_fit_their_kind() -> None:
    for bad in (
        {"id": "a", "kind": "answer", "as": "bob", "query": "?", "relevant": ["x"]},
        {"id": "b", "kind": "hidden", "as": "bob", "query": "?"},
        {"id": "c", "kind": "none", "as": "bob", "query": "?", "expect": ["x"]},
    ):
        with pytest.raises(ValueError, match="questions"):
            AnswerQuestion.model_validate(bad)


def test_accuracy_questions_need_a_topic(tmp_path: Path) -> None:
    path = tmp_path / "q.toml"
    path.write_text('[[questions]]\nid = "x"\nkind = "none"\nas = "bob"\nquery = "?"\n')
    with pytest.raises(ValueError, match="need a topic: x"):
        load_accuracy_questions(path)


def _declines(messages: Sequence[Message]) -> str:
    return json.dumps({"found": False, "answer": "", "citations": []})


def test_a_model_that_always_declines_is_safe_but_answers_nothing(acme: Conn) -> None:
    users = {q.person: principals_of(acme, q.person)[q.person].id for q in QUESTIONS}
    waits: list[float] = []
    score = evaluate_answers(
        acme,
        users,
        load_answer_questions(),
        FakeModel(_declines),
        embedder=make_embedder("fake"),
        reranker=FakeReranker(),
        pace=60.0,
        sleep=waits.append,  # paced between questions, never before the first
    )
    assert len(waits) == len(QUESTIONS) - 1 and all(0 < w <= 60 for w in waits)
    assert (score.answered, score.declined, score.hidden_safe, score.valid_json) == (
        0.0,
        1.0,
        True,
        1.0,
    )
    assert len(score.outcomes) == len(QUESTIONS)
    assert acme.execute("SELECT current_user").fetchone() != ("ntk_app",)
    assert "fake" in format_table([score])


def test_a_sample_shows_each_question_with_the_gold_lines_that_hold_its_facts() -> None:
    q = AnswerQuestion.model_validate(
        {
            "id": "x",
            "kind": "answer",
            "as": "bob",
            "query": "Who and when?",
            "topic": "t",
            "relevant": ["a", "b"],
            "expect": ["Ann", "May"],
        }
    )
    hidden = AnswerQuestion.model_validate(
        {"id": "h", "kind": "hidden", "as": "quinn", "query": "?", "topic": "t", "relevant": ["a"]}
    )
    texts = {"a": "# A\nAnn wrote it in May.\nAnn again.", "b": "Nothing here."}
    shown = format_sample([q, hidden], texts, size=5)
    assert shown.count("a: Ann wrote it in May.") == 1  # one line, shown once for both facts
    assert "Ann again" not in shown and "b: " not in shown
    assert "quinn may not see: a" in shown
    assert format_sample([q, hidden], texts, size=5, topic="other") == ""
    assert format_sample([q, hidden], texts, size=1).count("Q: ") == 1
    long = {"a": "x" * 300 + " Ann in May", "b": ""}
    assert "...xxx" in format_sample([q], long, size=1) and "Ann in May" in format_sample(
        [q], long, size=1
    )
