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
    PROVIDERS,
    FakeModel,
    HostedModel,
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
    """A stand-in for a model server: records requests, replies from a script.

    `lines` are sent as JSON lines (Ollama); `raw` replaces them with exact bytes (a hosted
    API's JSON or server-sent events), and `headers` are added to the reply.
    """

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.lines: list[dict[str, Any]] = []
        self.raw: bytes | None = None
        self.headers: dict[str, str] = {}

    def handler(self) -> type[BaseHTTPRequestHandler]:
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                stub.requests.append(
                    {
                        "path": self.path,
                        "authorization": self.headers.get("Authorization"),
                        **json.loads(self.rfile.read(length)),
                    }
                )
                self.send_response(stub.status)
                for name, value in stub.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                if stub.raw is not None:
                    self.wfile.write(stub.raw)
                    return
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
    assert sent["options"] == {"temperature": 0.0, "num_predict": 1024}  # no runaway replies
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


KEY = "test-key-not-real"


@pytest.fixture(params=sorted(PROVIDERS))
def provider(request: pytest.FixtureRequest) -> str:
    """Each hosted provider: they share one OpenAI-compatible client."""
    name: str = request.param
    return name


def test_hosted_complete_asks_for_strict_json_with_the_key_in_the_header(
    stub: tuple[Stub, str], provider: str
) -> None:
    state, url = stub
    state.raw = json.dumps({"choices": [{"message": {"content": '{"answer": "hi"}'}}]}).encode()
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    assert HostedModel(provider, "m", KEY, url).complete(ASK, schema=schema) == '{"answer": "hi"}'
    (sent,) = state.requests
    assert sent["path"] == "/chat/completions" and sent["authorization"] == f"Bearer {KEY}"
    assert sent["model"] == "m" and sent["stream"] is False and sent["temperature"] == 0.0
    assert sent["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "reply", "strict": True, "schema": schema},
    }
    assert sent["messages"][1] == {"role": "user", "content": "Hello?"}


def test_hosted_streams_server_sent_events_until_done(
    stub: tuple[Stub, str], provider: str
) -> None:
    state, url = stub
    events = [{"choices": [{"delta": {"content": p}}]} for p in ("Hel", "lo", "")]
    state.raw = (
        b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events)
        + b"data: [DONE]\n\ndata: ignored\n\n"
    )
    assert list(HostedModel(provider, "m", KEY, url).stream(ASK)) == ["Hel", "lo"]
    assert state.requests[0]["stream"] is True and "response_format" not in state.requests[0]


def test_hosted_errors_never_show_the_key(stub: tuple[Stub, str], provider: str) -> None:
    state, url = stub
    state.status, state.raw, state.headers = 429, b"{}", {"retry-after": "2"}
    with pytest.raises(ModelError, match=r"rate limited \(retry after 2s\)") as limited:
        HostedModel(provider, "m", KEY, url).complete(ASK)
    state.raw, state.headers = b'[{"error": {"details": [{"retryDelay": "17s"}]}}]', {}
    with pytest.raises(ModelError, match=r"rate limited \(retry after 17s\)"):
        HostedModel(provider, "m", KEY, url).complete(ASK)
    state.status, state.raw, state.headers = 401, b'{"error": "invalid key"}', {}
    with pytest.raises(ModelError, match="HTTP 401") as refused:
        HostedModel(provider, "m", KEY, url).complete(ASK)
    state.status, state.raw = 200, b'{"choices": []}'
    with pytest.raises(ModelError, match="no message content"):
        HostedModel(provider, "m", KEY, url).complete(ASK)
    state.raw = b"<html>proxy error</html>"
    with pytest.raises(ModelError, match="reply is not JSON"):
        HostedModel(provider, "m", KEY, url).complete(ASK)
    for error in (limited.value, refused.value):
        assert KEY not in str(error)


def test_hosted_never_follows_a_redirect_with_the_key(
    stub: tuple[Stub, str], provider: str
) -> None:
    state, url = stub
    state.status, state.raw, state.headers = 302, b"", {"Location": f"{url}/elsewhere"}
    with pytest.raises(ModelError, match="HTTP 302"):
        HostedModel(provider, "m", KEY, url).complete(ASK)
    assert [r["path"] for r in state.requests] == ["/chat/completions"]


def test_each_hosted_provider_needs_its_own_key(provider: str) -> None:
    spec = f"{provider}:some-model"
    with pytest.raises(ValueError, match=PROVIDERS[provider].key_name):
        make_model(spec)
    others = {name: KEY for name in PROVIDERS if name != provider}
    with pytest.raises(ValueError, match=PROVIDERS[provider].key_name):
        make_model(spec, api_keys=others)
    assert make_model(spec, api_keys={provider: KEY}).name == spec


def test_a_hosted_model_defaults_to_its_providers_address() -> None:
    gemini = HostedModel("gemini", "gemini-3.8-flash", KEY)
    assert gemini._url == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
