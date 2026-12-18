"""Fake model replies shared by answer and API tests (rule 5: reuse, don't copy)."""

import json
from collections.abc import Sequence

from ntk.llm.models import Message


def reply(found: bool, text: str, citations: Sequence[str]) -> str:
    """A reply in the answer prompt's JSON format."""
    return json.dumps({"found": found, "answer": text, "citations": list(citations)})


def cite_everything(messages: Sequence[Message]) -> str:
    """A greedy model: claims an answer and cites every source it was given."""
    count = messages[-1].content.count("<source ")
    ids = [f"S{i}" for i in range(1, count + 1)]
    return reply(True, " ".join(f"Fact [{s}]." for s in ids), ids)


def decline(messages: Sequence[Message]) -> str:
    return reply(False, "", [])
