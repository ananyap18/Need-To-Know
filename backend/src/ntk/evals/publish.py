"""Publish a release's eval reports: copy the newest runs into `evals/reports/<release>/`.

Runs land in `evals/runs/` (git-ignored). For a release, the newest report of each kind
(accuracy and leaks, each through `/ask` and through the agent, and judge) is copied,
Markdown and JSON, under a stable name, with an index that links them, ready to commit.
Leak reports never contain a marker's text (see `leaktest`), and accuracy reports hold only
Acme's invented data, so both are safe to publish.
"""

import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from ntk.evals.retrieval import RUNS_DIR
from ntk.seed.org import REPO_ROOT

REPORTS_DIR = REPO_ROOT / "evals" / "reports"
# /ask and the agent are published apart: `accuracy` and `accuracy-agent`, `leaks` and
# `leaks-agent`.
KINDS = ("accuracy", "accuracy-agent", "leaks", "leaks-agent", "judge")
_STAMP = re.compile(r"-\d{8}T\d{6}Z$")
_RELEASE = re.compile(r"^v?\d+\.\d+(\.\d+)?$")


def newest(kind: str, runs_dir: Path = RUNS_DIR) -> Path | None:
    """The newest `<kind>-<stamp>.json` with its Markdown beside it, or None."""
    found = sorted(
        p
        for p in runs_dir.glob(f"{kind}-*.json")
        if _STAMP.sub("", p.stem) == kind and p.with_suffix(".md").exists()
    )
    return found[-1] if found else None


def publish(release: str, runs_dir: Path = RUNS_DIR, reports_dir: Path = REPORTS_DIR) -> Path:
    """Copy the newest runs into `reports_dir/<release>/` and write its index; returns the
    folder. Kinds with no run are listed as missing, so a gap is visible."""
    if not _RELEASE.match(release):
        raise ValueError("a release looks like 0.6 or v0.6.1")
    folder = reports_dir / release
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f"# Eval reports for {release}", "", f"Published {datetime.now(UTC):%Y-%m-%d}.", ""]
    for kind in KINDS:
        run = newest(kind, runs_dir)
        if run is None:
            lines.append(f"- **{kind}:** no run yet")
            continue
        for suffix in (".json", ".md"):
            shutil.copyfile(run.with_suffix(suffix), folder / f"{kind}{suffix}")
        lines.append(f"- **{kind}:** [{kind}.md]({kind}.md) (from `{run.stem}`)")
    (folder / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder
