import pytest

import ntk


def test_version_is_set() -> None:
    assert ntk.__version__ == "0.1.0"


def test_cli_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    ntk.main()
    assert capsys.readouterr().out.strip() == "ntk 0.1.0"
