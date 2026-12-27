"""Publishing a release's reports copies the newest run of each kind and indexes them."""

from pathlib import Path

import pytest

from ntk.evals.publish import publish


def _run(runs: Path, name: str, text: str) -> None:
    (runs / f"{name}.json").write_text(f'{{"r": "{text}"}}')
    (runs / f"{name}.md").write_text(text)


def test_the_newest_run_of_each_kind_is_published(tmp_path: Path) -> None:
    runs, reports = tmp_path / "runs", tmp_path / "reports"
    runs.mkdir()
    _run(runs, "accuracy-20261201T000000Z", "old")
    _run(runs, "accuracy-20261227T000000Z", "new")
    _run(runs, "leaks-20261227T000000Z", "0 leaks")
    (runs / "judge-20261227T000000Z.json").write_text("{}")  # no Markdown beside it: skipped
    folder = publish("0.6", runs, reports)
    assert (folder / "accuracy.md").read_text() == "new"
    assert (folder / "leaks.json").exists() and not (folder / "judge.md").exists()
    index = (folder / "README.md").read_text()
    assert "[accuracy.md](accuracy.md)" in index and "**judge:** no run yet" in index


def test_a_release_name_must_look_like_a_version(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="release"):
        publish("../../etc", tmp_path, tmp_path)


def test_agent_runs_are_published_beside_the_ask_runs(tmp_path: Path) -> None:
    runs, reports = tmp_path / "runs", tmp_path / "reports"
    runs.mkdir()
    _run(runs, "accuracy-20261227T000000Z", "ask")
    _run(runs, "accuracy-agent-20261228T000000Z", "agent")  # newer, but another kind
    folder = publish("0.6", runs, reports)
    assert (folder / "accuracy.md").read_text() == "ask"
    assert (folder / "accuracy-agent.md").read_text() == "agent"
    assert "**leaks-agent:** no run yet" in (folder / "README.md").read_text()
