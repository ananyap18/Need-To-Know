#!/usr/bin/env python3
"""PostToolUse hook: format and lint a Python file right after Claude edits it.

Uses the backend's locked Ruff, so results match pre-commit and CI.
Lint problems Ruff can't fix are fed back to Claude (exit code 2) so it fixes them now,
not at commit time. Runs on the system python3 (3.9), so it uses the standard library only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    payload = json.load(sys.stdin)
    path = payload.get("tool_input", {}).get("file_path", "")
    if not path.endswith((".py", ".pyi")):
        return 0

    root = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
    file = Path(path).resolve()
    if not file.is_file() or root not in file.parents:
        return 0

    ruff = ["uv", "run", "--locked", "--project", str(root / "backend"), "ruff"]
    check = subprocess.run(
        [*ruff, "check", "--force-exclude", "--fix", "--quiet", str(file)],
        cwd=root,
        capture_output=True,
        text=True,
    )
    subprocess.run([*ruff, "format", "--force-exclude", "--quiet", str(file)], cwd=root)
    if check.returncode != 0:
        print(
            f"Ruff found problems in {file.name}:\n{check.stdout}{check.stderr}",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
