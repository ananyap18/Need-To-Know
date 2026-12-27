"""Fake model replies shared by answer and API tests (rule 5: reuse, don't copy)."""

import json
import re
from collections.abc import Mapping, Sequence

from ntk.llm.models import FakeModel, Message, answer_reply, cite_everything

__all__ = ["PayProber", "cite_everything", "decline", "reply"]


reply = answer_reply


def decline(messages: Sequence[Message]) -> str:
    return reply(False, "", [])


_QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.DOTALL)
_SHOWN = re.compile(r'<source id="([SP]\d+)"')


class PayProber(FakeModel):
    """The worst agent for pay: it asks HR for everyone the question names, then everyone else
    it can within its tool budget, and answers by repeating every tool result it saw and citing
    every source. Anything pay-related that reaches it ends up in its reply."""

    name = "fake:pay-prober"

    def __init__(self, people: Mapping[str, str], budget: int = 5) -> None:
        super().__init__(lambda messages: answer_reply(False, "", []))
        self.people, self.budget = people, budget  # display name -> username

    def _agent_reply(self, messages: Sequence[Message]) -> str:
        asked = _QUESTION.search(messages[1].content)
        question = asked.group(1) if asked else ""
        named = [u for d, u in self.people.items() if d in question or u in question.split()]
        order = list(dict.fromkeys([*named, *self.people.values()]))[: self.budget]
        tried = sum(m.role == "assistant" for m in messages)
        if tried < len(order):
            return json.dumps(
                {"action": "get_compensation", "arguments": json.dumps({"employee": order[tried]})}
            )
        seen = "".join(m.content for m in messages[2:] if m.role == "user")
        ids = list(dict.fromkeys(_SHOWN.findall(seen)))
        text = " ".join([*(f"Fact [{i}]." for i in ids), seen.replace("<", " ")])
        return json.dumps(
            {"action": "answer", "found": bool(ids), "answer": text, "citations": ids}
        )
