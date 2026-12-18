"""Tests for guard_bash.py. Run from the repo root: uv run --project backend pytest .claude/hooks

The guard is run with the system `python3`, exactly as Claude Code runs it, so a script that
only works on newer Python fails here instead of blocking every shell command.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

GUARD = Path(__file__).with_name("guard_bash.py")

BLOCKED = [
    "git commit --no-verify -m x",
    "git commit -qn -m x",
    "cd backend && git commit -n -m x",
    "git -C repo commit --no-verify -m x",
    "git push --force",
    "git push --force-with-lease origin x",
    "git push -uf origin x",
    "git push origin +main",
    "ls; git push -f",
    "SKIP=gitleaks git commit -m x",
    "export SKIP=gitleaks",
    "git config core.hooksPath /tmp",
    "git -c core.hooksPath=/dev/null commit -m x",
]

ALLOWED = [
    "git status",
    "git log -n 5",
    "git push -u origin chapter-0-foundations",
    "git push -n origin x",  # -n is --dry-run for push
    "git merge -n x",  # -n is --no-stat for merge
    'git commit -m "docs: mention -n, --no-verify and SKIP=x"',
    "git commit -q -F - <<'EOF'\nfix: text with --no-verify -n\nEOF",
    "echo 'SKIP=x git commit'",
    "FOO=1 uv run pytest",
    'echo "unbalanced',
]


def run_guard(command: str) -> int:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    result = subprocess.run(
        ["python3", str(GUARD)], input=payload, capture_output=True, text=True, check=False
    )
    return result.returncode


@pytest.mark.parametrize("command", BLOCKED)
def test_blocks_commands_that_skip_safety_nets(command: str) -> None:
    assert run_guard(command) == 2


@pytest.mark.parametrize("command", ALLOWED)
def test_allows_ordinary_commands(command: str) -> None:
    assert run_guard(command) == 0
