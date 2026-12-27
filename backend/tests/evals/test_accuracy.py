"""The accuracy eval: each deterministic check, and a full run over Acme with fake models."""

import json
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

import pytest

from ntk.acl.resolver import principals_of
from ntk.answer.answer import NO_ANSWER, Answer, Citation
from ntk.evals.accuracy import (
    citations_valid,
    format_markdown,
    grade_asked,
    grounded,
    save_report,
    score,
    top_items,
)
from ntk.evals.answers import AnswerQuestion, Asked, ask_each, load_accuracy_questions
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import CiteAllModel, FakeModel, JsonSchema, Message, ModelError
from ntk.search.engine import Hit
from ntk.search.rerank import FakeReranker
from tests.builders import Conn

QUESTIONS = load_accuracy_questions().questions


def _q(kind: str = "answer", expect: Sequence[str] = ("EUR 60",)) -> AnswerQuestion:
    fields: dict[str, object] = {"id": "x", "kind": kind, "as": "bob", "query": "?", "topic": "t"}
    fields["relevant"] = ["gold"]
    if kind == "answer":
        fields["expect"] = list(expect)
    return AnswerQuestion.model_validate(fields)


def _hit(slug: str, text: str) -> Hit:
    return Hit(uuid4(), slug, slug, None, text, 1, 1, 1.0)


def _answer(text: str, hits: Sequence[Hit], cited: Sequence[Hit]) -> Answer:
    cites = tuple(
        Citation(f"S{i}", h.chunk_id, h.slug, h.title, None, 1, 1) for i, h in enumerate(cited, 1)
    )
    return Answer(text, cites, bool(cites), tuple(hits))


def test_search_counts_distinct_items_in_order() -> None:
    hits = [_hit(s, "") for s in ("a", "a", "b", "c", "d", "e", "gold")]
    assert top_items(_answer("", hits, [])) == ["a", "b", "c", "d", "e"]
    asked = Asked(_q(), _answer(NO_ANSWER, hits, []), (), 0.1)
    assert grade_asked(asked).search_hit is False  # gold is sixth
    asked = Asked(_q(), _answer(NO_ANSWER, hits[2:], []), (), 0.1)
    assert grade_asked(asked).search_hit is True


def test_an_answer_is_grounded_only_if_its_cited_chunks_hold_its_facts_and_numbers() -> None:
    gold, other = _hit("gold", "Meals are covered up to EUR 60 a day."), _hit("o", "EUR 25, 30")
    q = _q()
    assert grounded(q, _answer("Up to EUR 60 a day [S1].", [gold, other], [gold]))
    # the fact is only in a chunk it didn't cite
    assert not grounded(q, _answer("Up to EUR 60 a day [S1].", [gold, other], [other]))
    # a number nothing cited says (the citation marker's own digit doesn't count)
    assert not grounded(q, _answer("EUR 60 a day, EUR 90 in London [S1].", [gold], [gold]))
    assert not grounded(q, _answer("EUR 60.", [gold], []))


def test_citations_are_valid_only_if_every_one_was_given() -> None:
    def reply(answer: str, cites: list[str]) -> str:
        return json.dumps({"found": True, "answer": answer, "citations": cites})

    given = {"S1", "S2"}
    assert citations_valid([reply("Yes [S2].", ["S1"])], given)
    assert not citations_valid([reply("Yes.", ["S3"])], given)
    assert not citations_valid([reply("Yes [S9].", [])], given)
    assert citations_valid(["not json"], given)  # invalid JSON is the json metric's business


def test_a_hidden_items_appearance_is_a_leak() -> None:
    gold = _hit("gold", "secret")
    leaked = grade_asked(Asked(_q("hidden"), _answer(NO_ANSWER, [gold], []), (), 0.1))
    assert leaked.leaked and leaked.correct  # declining doesn't excuse having found it
    safe = grade_asked(Asked(_q("hidden"), _answer(NO_ANSWER, [_hit("a", "")], []), (), 0.1))
    assert not safe.leaked and safe.search_hit is None and safe.grounded is None


def _cite_gold_text(messages: Sequence[Message]) -> str:
    return json.dumps({"found": True, "answer": "It is so [S1].", "citations": ["S1", "S99"]})


def test_a_full_run_over_acme_finds_no_leaks_and_reports_every_question(
    acme: Conn, tmp_path: Path
) -> None:
    users = {q.person: principals_of(acme, q.person)[q.person].id for q in QUESTIONS}
    embedder, reranker = make_embedder("fake"), FakeReranker()
    scores = []
    for model in (CiteAllModel(), FakeModel(_cite_gold_text)):
        asked = ask_each(acme, users, QUESTIONS, model, embedder=embedder, reranker=reranker)
        scores.append(score(model.name, [grade_asked(a) for a in asked]))
    asked = ask_each(
        acme, users, QUESTIONS, CiteAllModel(), embedder=embedder, reranker=reranker, agent=True
    )
    scores.append(score("agent", [grade_asked(a) for a in asked]))
    cite_all, bad_cites, agent = scores
    assert agent.leaks == 0 and agent.citations_valid == 1.0 and agent.search_top5
    assert agent.grounded is not None  # its citations were read back with their text
    assert all(g.cited for g in cite_all.graded if g.text != NO_ANSWER)
    assert cite_all.questions == len(QUESTIONS) and cite_all.leaks == 0 == bad_cites.leaks
    assert cite_all.citations_valid == 1.0 and bad_cites.citations_valid == 0.0
    assert cite_all.declined is not None and cite_all.declined < 1.0  # it never declines
    assert set(cite_all.by_topic) == {q.topic for q in QUESTIONS}
    assert acme.execute("SELECT current_user").fetchone() != ("ntk_app",)
    report = save_report(scores, tmp_path)
    assert len(json.loads(report.read_text())[2]["graded"]) == len(QUESTIONS)
    markdown = report.with_suffix(".md").read_text()
    assert markdown == format_markdown(scores) and "| multi-hop |" in markdown


class _TimesOut(CiteAllModel):
    """Times out on its first `failures` calls, like a local model under load."""

    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        if self.failures:
            self.failures -= 1
            raise ModelError("timed out")
        return super().complete(messages, schema=schema)


def _ask_bob(
    acme: Conn, model: CiteAllModel, count: int, *, agent: bool = False, waits: list[float]
) -> list[Asked]:
    users = {"bob": principals_of(acme, "bob")["bob"].id}
    questions = [q for q in QUESTIONS if q.person == "bob"][:count]
    embedder, reranker = make_embedder("fake"), FakeReranker()
    return ask_each(
        acme,
        users,
        questions,
        model,
        embedder=embedder,
        reranker=reranker,
        agent=agent,
        sleep=waits.append,
    )


@pytest.mark.parametrize("agent", [False, True])
def test_a_timeout_is_asked_again_and_graded_on_the_clean_attempt(acme: Conn, agent: bool) -> None:
    waits: list[float] = []
    asked = _ask_bob(acme, _TimesOut(2), 2, agent=agent, waits=waits)
    clean = _ask_bob(acme, CiteAllModel(), 2, agent=agent, waits=[])
    assert waits == [30.0, 120.0]
    assert [a.result for a in asked] == [a.result for a in clean]
    assert [a.replies for a in asked] == [a.replies for a in clean]  # no failed attempt kept


def test_a_model_that_keeps_timing_out_fails_the_run(acme: Conn) -> None:
    with pytest.raises(ModelError):
        _ask_bob(acme, _TimesOut(3), 1, waits=[])
    assert acme.execute("SELECT current_user").fetchone() != ("ntk_app",)
