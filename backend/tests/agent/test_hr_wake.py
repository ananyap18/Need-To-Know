"""Waking a hosted HR at startup: https only, nothing about any user sent, failures ignored."""

import pytest

from ntk.agent.hr import wake


def test_wakes_a_hosted_hr_at_its_health_check() -> None:
    asked: list[str] = []
    thread = wake("https://hr.example.com/", asked.append)
    assert thread is not None
    thread.join(timeout=5)
    assert asked == ["https://hr.example.com/health"]


@pytest.mark.parametrize("url", ["http://localhost:8100", "http://127.0.0.1:8100"])
def test_leaves_a_local_hr_alone(url: str) -> None:
    asked: list[str] = []
    assert wake(url, asked.append) is None
    assert asked == []


def test_a_failed_wake_is_ignored() -> None:
    def down(url: str) -> object:
        raise OSError("unreachable")

    thread = wake("https://hr.example.com", down)
    assert thread is not None
    thread.join(timeout=5)
    assert not thread.is_alive()
