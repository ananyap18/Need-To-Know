"""The model interface: the fake model, model selection, and the Ollama client against a stub."""

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from ntk.config import Settings
from ntk.llm.models import (
    FakeModel,
    Message,
    ModelError,
    OllamaModel,
    UnknownModel,
    make_model,
)

ASK = [Message("system", "Be brief."), Message("user", "Hello?")]


def test_the_fake_model_replies_records_and_streams() -> None:
    model = FakeModel(lambda messages: f"You said: {messages[-1].content}")
    assert model.complete(ASK) == "You said: Hello?"
    assert "".join(model.stream(ASK)) == "You said: Hello?"
    assert list(model.stream(ASK)) == ["You ", "said: ", "Hello?"]
    assert model.calls == [tuple(ASK)] * 3


def test_model_specs_pick_a_provider() -> None:
    assert make_model("fake").name == "fake"
    assert make_model("ollama:qwen3:4b").name == "ollama:qwen3:4b"
    for spec in ("", "ollama", "ollama:", "openai:gpt", "claude", "fake:other"):
        with pytest.raises(UnknownModel):
            make_model(spec)


def test_the_citing_fake_cites_every_source_it_is_shown() -> None:
    prompt = 'Question?\n<source id="S1" title="a">x</source>\n<source id="S2" title="b">y</source>'
    reply = json.loads(make_model("fake:cite-all").complete([Message("user", prompt)]))
    assert reply == {"found": True, "answer": "Fact [S1]. Fact [S2].", "citations": ["S1", "S2"]}


@pytest.mark.parametrize(
    ("provider", "model", "spec"),
    [
        ("fake", "", "fake"),
        ("fake", "cite-all", "fake:cite-all"),
        ("ollama", "qwen3:4b", "ollama:qwen3:4b"),
    ],
)
def test_settings_name_the_model(provider: str, model: str, spec: str) -> None:
    assert Settings(llm_provider=provider, llm_model=model).llm_spec() == spec


class Stub:
    """A stand-in for Ollama's /api/chat: records requests, replies from a script."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.lines: list[dict[str, Any]] = []

    def handler(self) -> type[BaseHTTPRequestHandler]:
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                stub.requests.append({"path": self.path, **json.loads(self.rfile.read(length))})
                self.send_response(stub.status)
                self.end_headers()
                if stub.status != 200:
                    self.wfile.write(b'{"error":"model not found"}')
                    return
                for line in stub.lines:
                    self.wfile.write(json.dumps(line).encode() + b"\n")

            def log_message(self, *args: object) -> None:
                pass

        return Handler


@pytest.fixture
def stub() -> Iterator[tuple[Stub, str]]:
    state = Stub()
    server = HTTPServer(("127.0.0.1", 0), state.handler())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield state, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_complete_sends_the_conversation_and_schema(stub: tuple[Stub, str]) -> None:
    state, url = stub
    state.lines = [{"message": {"role": "assistant", "content": '{"answer": "hi"}'}, "done": True}]
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    assert OllamaModel("tiny", url).complete(ASK, schema=schema) == '{"answer": "hi"}'
    (sent,) = state.requests
    assert sent["path"] == "/api/chat"
    assert sent["model"] == "tiny" and sent["stream"] is False and sent["format"] == schema
    assert sent["options"] == {"temperature": 0.0}
    assert sent["messages"] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hello?"},
    ]


def test_stream_yields_pieces_until_done(stub: tuple[Stub, str]) -> None:
    state, url = stub
    state.lines = [
        {"message": {"content": "Hel"}, "done": False},
        {"message": {"content": "lo"}, "done": False},
        {"message": {"content": ""}, "done": True},
        {"message": {"content": "ignored"}, "done": False},
    ]
    assert list(OllamaModel("tiny", url).stream(ASK)) == ["Hel", "lo"]
    assert state.requests[0]["stream"] is True and "format" not in state.requests[0]


def test_errors_become_model_errors(stub: tuple[Stub, str]) -> None:
    state, url = stub
    state.lines = [{"error": "out of memory"}]
    with pytest.raises(ModelError, match="out of memory"):
        list(OllamaModel("tiny", url).stream(ASK))
    state.lines = [{"done": True}]
    with pytest.raises(ModelError, match="no message content"):
        OllamaModel("tiny", url).complete(ASK)
    state.status = 404
    with pytest.raises(ModelError, match=r"HTTP 404: .*model not found"):
        OllamaModel("tiny", url).complete(ASK)


def test_an_unreachable_server_is_a_model_error() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again before use: nothing listens there
    with pytest.raises(ModelError, match="can't reach Ollama"):
        OllamaModel("tiny", f"http://127.0.0.1:{port}", timeout=2).complete(ASK)
