"""Fake model replies shared by answer and API tests (rule 5: reuse, don't copy)."""

from collections.abc import Sequence

from ntk.llm.models import Message, answer_reply, cite_everything

__all__ = ["cite_everything", "decline", "reply"]


reply = answer_reply


def decline(messages: Sequence[Message]) -> str:
    return reply(False, "", [])
