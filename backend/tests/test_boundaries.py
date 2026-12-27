"""NeedToKnow, the mock HR system and the leak tester are separate products.

Neither of ntk and mockhr imports the other, and the leak tester imports neither: it must work
against any assistant. (ntk may import leaktest, to test itself with it.)
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"


def _imports(package: str) -> set[str]:
    found: set[str] = set()
    for path in (SRC / package).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.add(node.module.split(".")[0])
    return found


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [("ntk", "mockhr"), ("mockhr", "ntk"), ("leaktest", "ntk"), ("leaktest", "mockhr")],
)
def test_packages_do_not_import_each_other(package: str, forbidden: str) -> None:
    assert forbidden not in _imports(package)
