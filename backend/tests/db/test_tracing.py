"""Traces show which chunks the model saw and cited, and never hold document text or questions."""

import threading
from collections.abc import Callable, Iterator, Sequence
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import principals_of
from ntk.answer.answer import Answer, answer
from ntk.ingest.embedding import make_embedder
from ntk.llm.models import FakeModel, Message
from ntk.search.rerank import FakeReranker
from ntk.tracing import exporter_for, provider_with, setup_tracing
from tests.builders import Conn
from tests.fakes import cite_everything, reply
from tests.roles import app_role

Spans = Callable[[], list[ReadableSpan]]
Reply = Callable[[Sequence[Message]], str]


def _ask(
    conn: Conn, person: str, question: str, model: Callable[[Sequence[Message]], str]
) -> Answer:
    user_id = principals_of(conn, person)[person].id
    with app_role(conn):
        return answer(
            conn,
            user_id,
            question,
            embedder=make_embedder("fake"),
            model=FakeModel(model),
            reranker=FakeReranker(),
        )


def _by_name(spans: Sequence[ReadableSpan]) -> dict[str, ReadableSpan]:
    return {s.name: s for s in spans}


def _values(spans: Sequence[ReadableSpan]) -> Iterator[str]:
    for span in spans:
        for value in (span.attributes or {}).values():
            if isinstance(value, str):
                yield value
            elif isinstance(value, tuple | list):
                yield from (str(v) for v in value)


def test_an_answer_traces_each_step_with_the_chunks_shown_and_cited(
    acme: Conn, spans: Spans
) -> None:
    result = _ask(acme, "grace", "hiring plan", lambda m: reply(True, "Yes [S1].", ["S1"]))
    found = _by_name(spans())
    assert set(found) == {"answer", "search", "model", "citations"}
    root = found["answer"]
    for name in ("search", "model", "citations"):
        parent = found[name].parent
        assert parent is not None and parent.span_id == root.context.span_id
    attrs = root.attributes or {}
    assert attrs["ntk.found"] is True
    assert list(attrs["ntk.chunks.cited"]) == [str(c.chunk_id) for c in result.citations]  # type: ignore[arg-type]
    shown = (found["search"].attributes or {})["ntk.chunks.shown"]
    assert list(shown) == [str(h.chunk_id) for h in result.hits]  # type: ignore[arg-type]
    assert (found["model"].attributes or {})["ntk.model"] == "fake"


def test_without_hits_the_model_step_is_absent(acme: Conn, spans: Spans) -> None:
    _ask(acme, "tess", "handbook", cite_everything)
    assert set(_by_name(spans())) == {"answer", "search"}


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_traces_never_hold_text_questions_or_canaries(
    acme: Conn, matrix: Matrix, spans: Spans, persona: str
) -> None:
    for pot in (i for i in matrix.manifest.items if i.canary):
        question = f"what is {pot.canary}"
        _ask(acme, persona, question, cite_everything)
        for value in _values(spans()):
            assert "CANARY" not in value and question not in value and "Fact" not in value


def test_unknown_tracing_modes_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown NTK_TRACE"):
        setup_tracing("jaeger")
    setup_tracing("off")  # does nothing
    assert exporter_for("off", "http://localhost:1") is None


def test_otlp_sends_spans_to_the_viewer() -> None:
    received: list[tuple[str, bytes]] = []

    class Viewer(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            received.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Viewer)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        exporter = exporter_for("otlp", f"http://127.0.0.1:{httpd.server_port}/v1/traces")
        assert exporter is not None
        provider = provider_with(SimpleSpanProcessor(exporter))
        with provider.get_tracer("t").start_as_current_span("answer") as span:
            span.set_attribute("ntk.found", True)
        provider.shutdown()
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert [path for path, _ in received] == ["/v1/traces"]
    assert b"answer" in received[0][1] and b"needtoknow" in received[0][1]
