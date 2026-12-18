#!/usr/bin/env python3
"""PreToolUse hook: block shell commands that would skip or undo the project's safety nets.

Blocks: skipping git hooks (`--no-verify`, `git commit -n`, `SKIP=`), force-pushing,
and pointing git at a different hooks folder. Exit code 2 blocks the command and
shows the reason to Claude. Commands are split into shell words (quotes respected),
so text inside a commit message never triggers a rule.

Runs on the system python3 (3.9), so it uses the standard library only.
"""

from __future__ import annotations

import json
import shlex
import sys
from collections.abc import Iterator

OPERATOR_CHARS = set("();<>|&")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SKIPS_HOOKS_WITH_NO_VERIFY = {
    "commit",
    "merge",
    "push",
    "am",
    "cherry-pick",
    "revert",
    "rebase",
}


def segments(command: str) -> Iterator[list[str]]:
    """Yield the words of each simple command, stopping at operators and redirections."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    current: list[str] = []
    in_redirect = False
    for token in lexer:
        if token and set(token) <= OPERATOR_CHARS:
            if current:
                yield current
            current = []
            # After `<<`, `>` etc. the next words belong to the redirection, not the command.
            in_redirect = token[0] in "<>"
            continue
        if not in_redirect:
            current.append(token)
    if current:
        yield current


def short_flags(word: str) -> str:
    """Letters of a short-option cluster like `-qn`, else ''."""
    return word[1:] if word.startswith("-") and not word.startswith("--") else ""


def env_assignments(words: list[str]) -> list[str]:
    """Variable assignments in a command: leading `NAME=value` words, or `export`/`env` args."""
    if words and words[0] in ("export", "env"):
        return [w for w in words[1:] if "=" in w and not w.startswith("-")]
    leading = []
    for w in words:
        if "=" not in w or w.startswith("-"):
            break
        leading.append(w)
    return leading


def check(words: list[str]) -> str | None:
    if any(w.startswith("SKIP=") for w in env_assignments(words)):
        return "Skipping pre-commit hooks with SKIP= is not allowed."

    # Find `git <subcommand> <args...>`, skipping env assignments and git's global options.
    try:
        i = words.index("git")
    except ValueError:
        return None
    if any(w.lower().startswith("core.hookspath") for w in words[i:]):
        return "Changing where git looks for hooks is not allowed from an agent session."
    i += 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in GIT_OPTIONS_WITH_VALUE else 1
    if i >= len(words):
        return None
    sub, args = words[i], words[i + 1 :]

    if sub in SKIPS_HOOKS_WITH_NO_VERIFY and "--no-verify" in args:
        return "Skipping git hooks with --no-verify is not allowed: fix what the hook reports."
    if sub == "commit" and any("n" in short_flags(a) for a in args):
        return "`git commit -n` skips the git hooks; that is not allowed."
    if sub == "push" and any(a.startswith(("--force", "+")) or "f" in short_flags(a) for a in args):
        return "Force-pushing is not allowed: it rewrites shared history."
    return None


def main() -> int:
    payload = json.load(sys.stdin)
    command = payload.get("tool_input", {}).get("command", "")
    try:
        found = (check(words) for words in segments(command))
        reason = next((r for r in found if r), None)
    except ValueError:  # unbalanced quotes: the shell will reject it anyway
        return 0
    if reason:
        print(f"Blocked by .claude/hooks/guard_bash.py: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
