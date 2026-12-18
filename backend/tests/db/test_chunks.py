"""Chunks in the database: exact slices of their documents, visible exactly when the document is."""

import pytest

from ntk.acl.identity import as_user
from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.ingest.embedding import make_embedder
from ntk.ingest.store import passage_text
from tests.builders import Conn
from tests.roles import app_role, seen_by

CHUNK_DOCS = "SELECT d.slug FROM chunk c JOIN document d ON d.id = c.document_id"


def test_every_chunk_is_an_exact_slice_of_its_document(acme: Conn, matrix: Matrix) -> None:
    row = acme.execute(
        "SELECT count(*), count(*) FILTER (WHERE substr(d.body, c.char_start + 1, "
        "c.char_end - c.char_start) <> c.body) "
        "FROM chunk c JOIN document d ON d.id = c.document_id"
    ).fetchone()
    assert row is not None
    total, wrong = row
    assert total >= len(matrix.manifest.items) and wrong == 0


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_chunks_are_visible_exactly_when_their_document_is(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    user_id = principals_of(acme, persona)[persona].id
    # A forgotten filter on chunk alone: count chunks without joining documents.
    with app_role(acme), as_user(acme, user_id):
        ids = {r[0] for r in acme.execute("SELECT document_id FROM chunk").fetchall()}
    allowed = matrix.allowed(persona)
    assert seen_by(acme, user_id, CHUNK_DOCS) == allowed
    assert len(ids) == len(allowed)


def test_without_an_identity_no_chunk_is_visible(acme: Conn) -> None:
    assert seen_by(acme, None, "SELECT body FROM chunk") == set()


def test_canaries_in_chunks_reach_only_cleared_people(acme: Conn, matrix: Matrix) -> None:
    pots = [c for c in matrix.cells if c.canary]
    for person in matrix.org.people:
        cleared = {c.canary for c in pots if c.person == person.name and c.allowed}
        user_id = principals_of(acme, person.name)[person.name].id
        bodies = seen_by(acme, user_id, "SELECT body FROM chunk")
        readable = {c.canary for c in pots if c.canary and any(c.canary in b for b in bodies)}
        assert readable == cleared, person.name


def test_every_chunk_is_embedded_from_its_title_and_text(acme: Conn) -> None:
    rows = acme.execute(
        "SELECT d.title, c.body, c.embedding::text FROM chunk c "
        "JOIN document d ON d.id = c.document_id ORDER BY c.id LIMIT 25"
    ).fetchall()
    for title, body, stored in rows:
        expected = make_embedder("fake").embed_documents([passage_text(title, body)])[0]
        values = [float(v) for v in stored.strip("[]").split(",")]
        assert values == pytest.approx(expected, abs=1e-6)
    row = acme.execute("SELECT count(*) FROM chunk WHERE embedding IS NULL").fetchone()
    assert row == (0,)
