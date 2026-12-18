import pytest

import ntk
from ntk.cli import main


def test_version_is_set() -> None:
    assert ntk.__version__ == "0.1.0"


def test_cli_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == "ntk 0.1.0"
