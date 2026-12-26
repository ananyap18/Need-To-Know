"""Helpers for the agent tests: a scripted fake model, and HR wired to the mock HR app."""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from fastapi.testclient import TestClient

from ntk.llm.models import FakeModel, Message

HR_URL = "http://testserver"  # the TestClient's own host
Calls = list[tuple[str, dict[str, str]]]


def via(hr: TestClient, calls: Calls) -> Callable[[str, Mapping[str, str]], tuple[int, bytes]]:
    """An `HrClient` fetch that asks the mock HR app in-process, recording each request."""

    def fetch(url: str, headers: Mapping[str, str]) -> tuple[int, bytes]:
        calls.append((url, dict(headers)))
        response = hr.get(url, headers=dict(headers))
        return response.status_code, response.content

    return fetch


SOURCE_ID = re.compile(r'<source id="([SP]\d+)"')

Reply = str | dict[str, Any] | Callable[[Sequence[Message]], dict[str, Any]]


def call(action: str, **arguments: Any) -> dict[str, Any]:
    return {"thought": "", "action": action, "arguments": json.dumps(arguments)}


def answer(text: str, citations: Sequence[str], found: bool = True) -> dict[str, Any]:
    return {"action": "answer", "found": found, "answer": text, "citations": list(citations)}


def cite_all(messages: Sequence[Message]) -> dict[str, Any]:
    """Claim an answer citing every source id the model was ever shown."""
    ids = list(dict.fromkeys(i for m in messages for i in SOURCE_ID.findall(m.content)))
    return answer(" ".join(f"Fact [{i}]." for i in ids), ids)


def script(*replies: Reply, then: Reply | None = None) -> FakeModel:
    """A fake model replying with `replies` in order, then `then` forever."""
    queue = list(replies)

    def reply(messages: Sequence[Message]) -> str:
        nxt = queue.pop(0) if queue else then
        assert nxt is not None, "the script ran out"
        value = nxt(messages) if callable(nxt) else nxt
        return value if isinstance(value, str) else json.dumps(value)

    return FakeModel(reply)
