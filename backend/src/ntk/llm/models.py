"""Chat models behind one small interface, so the provider can change without touching answers.

- `OllamaModel`: a local open model through Ollama's HTTP API (free, no account). Uses only the
  standard library, so there's no client package to trust.
- `FakeModel`: deterministic, for every unit and integration test (CLAUDE.md rule 5).
- A free hosted tier (for the public demo) and Claude can be added as more providers later.

`make_model("ollama:<model>")` or `make_model("fake")` picks one; the setting is `NTK_LLM`.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

Role = Literal["system", "user", "assistant"]
JsonSchema = Mapping[str, Any]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str


class ModelError(RuntimeError):
    """The model could not be reached or answered with something unusable."""


class ChatModel(Protocol):
    name: str

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        """The whole reply. With `schema`, the reply is JSON meant to match it (still check it)."""
        ...

    def stream(self, messages: Sequence[Message]) -> Iterator[str]:
        """The reply in pieces, as the model produces them."""
        ...


class FakeModel:
    """Replies with `reply(messages)`; by default, a fixed text. Streams it word by word."""

    name = "fake"

    def __init__(self, reply: Callable[[Sequence[Message]], str] | None = None) -> None:
        self._reply = reply or (lambda messages: "This is the fake model's reply.")
        self.calls: list[tuple[Message, ...]] = []  # what the model was shown, for assertions

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        self.calls.append(tuple(messages))
        return self._reply(messages)

    def stream(self, messages: Sequence[Message]) -> Iterator[str]:
        text = self.complete(messages)
        words = text.split(" ")
        for i, word in enumerate(words):
            yield word if i == len(words) - 1 else word + " "


class OllamaModel:
    """A model served by Ollama (https://ollama.com), by default on this machine."""

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        *,
        timeout: float = 300.0,
        temperature: float = 0.0,
    ) -> None:
        self.name = f"ollama:{model}"
        self._model = model
        self._url = base_url.rstrip("/") + "/api/chat"
        self._timeout = timeout
        self._temperature = temperature

    def _request(
        self, messages: Sequence[Message], *, stream: bool, schema: JsonSchema | None
    ) -> Any:  # an http.client.HTTPResponse; typeshed types urlopen's result as Any
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": {"temperature": self._temperature},
        }
        if schema is not None:
            body["format"] = schema
        request = urllib.request.Request(  # noqa: S310 - the URL comes from settings, not users
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            return urllib.request.urlopen(request, timeout=self._timeout)  # noqa: S310
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            raise ModelError(f"{self.name}: HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ModelError(f"{self.name}: can't reach Ollama at {self._url} ({e})") from e

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        with self._request(messages, stream=False, schema=schema) as response:
            data = json.loads(response.read())
        content = data.get("message", {}).get("content")
        if not isinstance(content, str):
            raise ModelError(f"{self.name}: reply has no message content")
        return content

    def stream(self, messages: Sequence[Message]) -> Iterator[str]:
        with self._request(messages, stream=True, schema=None) as response:
            for line in response:
                if not line.strip():
                    continue
                data = json.loads(line)
                if "error" in data:
                    raise ModelError(f"{self.name}: {data['error']}")
                piece = data.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if data.get("done"):
                    return


class UnknownModel(ValueError):
    pass


def make_model(spec: str, *, ollama_url: str = "http://localhost:11434") -> ChatModel:
    """`fake`, or `ollama:<model>` (e.g. `ollama:qwen3:4b`)."""
    if spec == "fake":
        return FakeModel()
    provider, _, model = spec.partition(":")
    if provider == "ollama" and model:
        return OllamaModel(model, ollama_url)
    raise UnknownModel(f"unknown model {spec!r}: use 'fake' or 'ollama:<model>'")
