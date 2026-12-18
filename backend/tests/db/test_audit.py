"""The audit log: every answer is recorded, and the app can only append its own user's events."""

import json
from uuid import UUID

import psycopg
import pytest

from ntk.acl.identity import as_user
from ntk.acl.resolver import principals_of
from ntk.answer.answer import answer
from ntk.audit.log import record_answer
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel
from tests.builders import Conn
from tests.roles import app_role

EVENTS = (
    "SELECT user_id, action, question, model, shown_chunk_ids, cited_chunk_ids, found "
    "FROM audit_event ORDER BY at, id"
)
FORGED = (
    "INSERT INTO audit_event (user_id, action, question, model, shown_chunk_ids, "
    "cited_chunk_ids, found) VALUES (%s, 'answer', 'q', 'm', '{}', '{}', false)"
)


def _id(conn: Conn, person: str) -> UUID:
    return principals_of(conn, person)[person].id


def _ask(conn: Conn, person: str, question: str, reply: dict[str, object]) -> None:
    user_id = _id(conn, person)
    with app_role(conn):
        answer(
            conn,
            user_id,
            question,
            embedder=make_embedder("fake"),
            model=FakeModel(lambda m: json.dumps(reply)),
        )


def test_each_answer_records_what_was_asked_shown_and_cited(acme: Conn) -> None:
    _ask(acme, "grace", "hiring plan", {"found": True, "answer": "Yes [S1].", "citations": ["S1"]})
    _ask(acme, "bob", "hiring plan", {"found": False, "answer": "", "citations": []})
    _ask(acme, "tess", "handbook", {"found": True, "answer": "x [S1]", "citations": ["S1"]})
    # now() is the transaction's start time, so within one test all events share it.
    by_user = {row[0]: row for row in acme.execute(EVENTS).fetchall()}
    grace, bob, tess = (by_user[_id(acme, p)] for p in ("grace", "bob", "tess"))
    assert grace[:4] == (_id(acme, "grace"), "answer", "hiring plan", "fake")
    assert grace[5] == grace[4][:1] and grace[6] is True  # cited S1: the first chunk shown
    assert bob[0] == _id(acme, "bob") and bob[5] == [] and bob[6] is False and bob[4]
    assert tess[0] == _id(acme, "tess") and (tess[4], tess[5], tess[6]) == ([], [], False)


def test_the_app_cannot_read_change_or_delete_the_log(acme: Conn) -> None:
    _ask(acme, "grace", "hiring plan", {"found": False, "answer": "", "citations": []})
    grace = _id(acme, "grace")
    for statement in (
        "SELECT count(*) FROM audit_event",
        "UPDATE audit_event SET question = 'nothing'",
        "DELETE FROM audit_event",
    ):
        with (
            app_role(acme),
            as_user(acme, grace),
            pytest.raises(psycopg.errors.InsufficientPrivilege),
            acme.transaction(),
        ):
            acme.execute(statement)


def test_the_app_cannot_record_events_for_someone_else(acme: Conn) -> None:
    bob, grace = _id(acme, "bob"), _id(acme, "grace")
    with (
        app_role(acme),
        as_user(acme, bob),
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"),
        acme.transaction(),
    ):
        acme.execute(FORGED, [grace])


def test_without_an_identity_nothing_can_be_recorded(acme: Conn) -> None:
    grace = _id(acme, "grace")
    with (
        app_role(acme),
        pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"),
        acme.transaction(),
    ):
        acme.execute(FORGED, [grace])


def test_record_answer_writes_one_row(acme: Conn) -> None:
    grace = _id(acme, "grace")
    with app_role(acme):
        record_answer(acme, grace, "q?", model="m", shown=[], cited=[], found=False)
    assert acme.execute(EVENTS).fetchall() == [(grace, "answer", "q?", "m", [], [], False)]
