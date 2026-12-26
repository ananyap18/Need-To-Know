"""`ntk agent`, run as a command: it runs as the user and prints its steps."""

from tests.conftest import Run


def test_the_agent_command_prints_its_steps_and_gives_up_cleanly(ntk: Run) -> None:
    # The plain fake replies in no JSON format: each step is a bad reply until the limit.
    code, out, err = ntk("agent", "--as", "bob", "--model", "fake", "--max-steps", "2", "pto?")
    assert (code, err) == (0, "")
    assert out.splitlines()[:2] == ["1. ? -> bad_reply", "2. ? -> bad_reply"]
    assert "I couldn't find an answer" in out


def test_an_unknown_user_is_refused_before_anything_runs(ntk: Run) -> None:
    code, out, err = ntk("agent", "--as", "nobody", "--model", "fake", "pto?")
    assert (code, out) == (2, "") and "nobody" in err
