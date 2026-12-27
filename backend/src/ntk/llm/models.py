"""Chat models behind one small interface, so the provider can change without touching answers.

- `OllamaModel`: a local open model through Ollama's HTTP API (free, no account). Uses only the
  standard library, so there's no client package to trust.
- `FakeModel`: deterministic, for every unit and integration test (CLAUDE.md rule 5).
  `fake:cite-all` claims an answer citing every source it is shown: end-to-end tests start the
  API with it, so the sources a page shows are exactly what search let the user see. Asked as
  the agent (a schema with an `action`), it searches for the question once, then does the same.
- `HostedModel`: a hosted model behind an OpenAI-compatible API, for the public demo only:
  Google Gemini's free tier (D-047) or Groq's (D-043). Acme's data is fake; real company data
  would need a provider decision of its own.
- Claude can be added as another provider later.

`make_model("ollama:<model>")`, `make_model("gemini:<model>")`, `make_model("groq:<model>")`,
`make_model("fake")` or `make_model("fake:cite-all")` picks one; the settings are `LLM_PROVIDER`
and `LLM_MODEL` (and `GEMINI_API_KEY` or `GROQ_API_KEY` for a hosted one).
"""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from ntk.net import NO_REDIRECTS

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
        if schema is not None and "action" in schema.get("properties", {}):
            return self._agent_reply(messages)
        return self._reply(messages)

    def _agent_reply(self, messages: Sequence[Message]) -> str:
        return self._reply(messages)

    def stream(self, messages: Sequence[Message]) -> Iterator[str]:
        text = self.complete(messages)
        words = text.split(" ")
        for i, word in enumerate(words):
            yield word if i == len(words) - 1 else word + " "


def answer_reply(found: bool, text: str, citations: Sequence[str]) -> str:
    """A reply in the answer prompt's JSON format (`ntk.answer.prompt`)."""
    return json.dumps({"found": found, "answer": text, "citations": list(citations)})


def cite_everything(messages: Sequence[Message]) -> str:
    """A greedy fake: claims an answer and cites every `<source ...>` the prompt gave it."""
    count = messages[-1].content.count("<source ")
    ids = [f"S{i}" for i in range(1, count + 1)]
    return answer_reply(True, " ".join(f"Fact [{s}]." for s in ids), ids)


class CiteAllModel(FakeModel):
    """`fake:cite-all`: `cite_everything` for answers; as the agent, one search, then the same."""

    name = "fake:cite-all"

    def __init__(self) -> None:
        super().__init__(cite_everything)

    def _agent_reply(self, messages: Sequence[Message]) -> str:
        shown = "".join(m.content for m in messages[1:])
        ids = list(dict.fromkeys(_SHOWN_ID.findall(shown)))
        if "<tool_result" not in shown:
            asked = _QUESTION.search(messages[-1].content)
            query = asked.group(1).strip() if asked else messages[-1].content
            arguments = json.dumps({"query": query[:500]})
            return json.dumps(
                {
                    "thought": "",
                    "action": "search",
                    "arguments": arguments,
                    "found": False,
                    "answer": "",
                    "citations": [],
                }
            )
        return json.dumps(
            {
                "thought": "",
                "action": "answer",
                "arguments": "",
                "found": bool(ids),
                "answer": " ".join(f"Fact [{i}]." for i in ids),
                "citations": ids,
            }
        )


_SHOWN_ID = re.compile(r'<source id="([SP]\d+)"')
_QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.DOTALL)


class OllamaModel:
    """A model served by Ollama (https://ollama.com), by default on this machine.

    Replies stop after `max_tokens` generated tokens (Ollama's `num_predict`): a small model
    asked for a list can repeat itself until the request times out, holding the caller for
    minutes. A reply cut off there isn't valid JSON, so it fails like any malformed reply.
    """

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434",
        *,
        timeout: float = 300.0,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> None:
        self.name = f"ollama:{model}"
        self._model = model
        self._url = base_url.rstrip("/") + "/api/chat"
        self._timeout = timeout
        self._temperature = temperature
        self._max_tokens = max_tokens

    def _request(
        self, messages: Sequence[Message], *, stream: bool, schema: JsonSchema | None
    ) -> Any:  # an http.client.HTTPResponse; typeshed types urlopen's result as Any
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": {"temperature": self._temperature, "num_predict": self._max_tokens},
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
            with e:  # close the response the error holds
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


@dataclass(frozen=True)
class Provider:
    label: str
    base_url: str
    key_name: str  # the setting in .env that holds its API key


# Hosted providers with an OpenAI-compatible chat API and a free tier without a card.
PROVIDERS: Mapping[str, Provider] = {
    # https://ai.google.dev/gemini-api/docs/openai
    "gemini": Provider(
        "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"
    ),
    # https://console.groq.com/docs/api-reference
    "groq": Provider("Groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
}


RETRY_DELAY = re.compile(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"')


class HostedModel:
    """A model on a hosted provider's OpenAI-compatible chat API (`PROVIDERS`).

    The API key is sent only in the Authorization header and never appears in errors or logs.
    With a schema it asks for strict `json_schema` output; a 429 means the free tier's limit
    was hit.
    """

    def __init__(
        self,
        provider: str,
        model: str,
        api_key: str,
        base_url: str | None = None,
        *,
        timeout: float = 60.0,
        temperature: float = 0.0,
    ) -> None:
        about = PROVIDERS[provider]
        if not api_key:
            raise ValueError(f"{about.key_name} is not set: add it to .env (see .env.example)")
        self.name = f"{provider}:{model}"
        self._label = about.label
        base_url = base_url or about.base_url
        self._model = model
        self._key = api_key
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._timeout = timeout
        self._temperature = temperature

    def _request(
        self, messages: Sequence[Message], *, stream: bool, schema: JsonSchema | None
    ) -> Any:  # an http.client.HTTPResponse
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "temperature": self._temperature,
        }
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            }
        request = urllib.request.Request(  # noqa: S310 - the URL comes from code or tests
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}"},
            method="POST",
        )
        try:
            return NO_REDIRECTS.open(request, timeout=self._timeout)
        except urllib.error.HTTPError as e:
            with e:  # an HTTPError holds the open response: close it, or the socket leaks
                detail = e.read().decode(errors="replace")
                if e.code == 429:
                    # Groq sends a header; Gemini puts "retryDelay": "17s" in the body.
                    delay = RETRY_DELAY.search(detail)
                    wait = e.headers.get("retry-after") or (delay[1] if delay else "?")
                    raise ModelError(f"{self.name}: rate limited (retry after {wait}s)") from e
                detail = detail[:200]
                raise ModelError(f"{self.name}: HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ModelError(f"{self.name}: can't reach {self._label} ({type(e).__name__})") from e

    def complete(self, messages: Sequence[Message], *, schema: JsonSchema | None = None) -> str:
        with self._request(messages, stream=False, schema=schema) as response:
            try:
                data = json.loads(response.read())
            except ValueError as e:  # e.g. a proxy's HTML error page with status 200
                raise ModelError(f"{self.name}: reply is not JSON") from e
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            content = None
        if not isinstance(content, str):
            raise ModelError(f"{self.name}: reply has no message content")
        return content

    def stream(self, messages: Sequence[Message]) -> Iterator[str]:
        with self._request(messages, stream=True, schema=None) as response:
            for raw in response:
                line = raw.decode().strip()
                if not line.startswith("data:"):
                    continue
                payload = line.removeprefix("data:").strip()
                if payload == "[DONE]":
                    return
                data = json.loads(payload)
                if "error" in data:
                    raise ModelError(f"{self.name}: {data['error']}")
                choices = data.get("choices") or [{}]
                piece = choices[0].get("delta", {}).get("content") or ""
                if piece:
                    yield piece


class UnknownModel(ValueError):
    pass


def make_model(
    spec: str,
    *,
    ollama_url: str = "http://localhost:11434",
    api_keys: Mapping[str, str] | None = None,
) -> ChatModel:
    """`fake`, `fake:cite-all`, `ollama:<model>` (e.g. `ollama:qwen3:4b`) or `<provider>:<model>`
    for a hosted provider in `PROVIDERS` (e.g. `gemini:gemini-3.5-flash-lite`). `api_keys` maps
    provider names to their keys."""
    if spec == "fake":
        return FakeModel()
    if spec == "fake:cite-all":
        return CiteAllModel()
    provider, _, model = spec.partition(":")
    if provider == "ollama" and model:
        return OllamaModel(model, ollama_url)
    if provider in PROVIDERS and model:
        return HostedModel(provider, model, (api_keys or {}).get(provider, ""))
    hosted = ", ".join(f"'{name}:<model>'" for name in PROVIDERS)
    raise UnknownModel(
        f"unknown model {spec!r}: use 'fake', 'fake:cite-all', 'ollama:<model>' or {hosted}"
    )
