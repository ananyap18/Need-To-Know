"""`ntk search`, run as a command: results respect each user's access."""

import re

import pytest

from ntk.acl.matrix import PERSONAS, Matrix
from tests.conftest import Run


def _slugs(out: str) -> set[str]:
    return set(re.findall(r"\[([a-z0-9-]+), lines \d+-\d+\]", out))


def test_the_plan_example(ntk: Run) -> None:
    code, out, _ = ntk("search", "--as", "bob", "hiring plan")
    assert code == 0 and "hr-hiring-plan" not in out
    code, out, _ = ntk("search", "--as", "grace", "hiring plan")
    assert code == 0
    assert out.startswith("1. Hiring plan 2027")
    assert "hr-hiring-plan, lines" in out


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_results_stay_within_the_matrix(ntk: Run, matrix: Matrix, persona: str) -> None:
    for query in ("restructuring plan", "salary bands", "security incident", "runbook"):
        code, out, _ = ntk("search", "--as", persona, "--limit", "50", query)
        assert code == 0
        assert _slugs(out) <= matrix.allowed(persona), (persona, query)


def test_no_results_and_unknown_users_are_reported(ntk: Run) -> None:
    assert ntk("search", "--as", "tess", "handbook") == (0, "No results.\n", "")
    code, out, err = ntk("search", "--as", "nobody", "handbook")
    assert (code, out, err.strip()) == (2, "", "No user named 'nobody'.")
