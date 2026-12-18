"""The resolver's `explain` gives each persona exactly the matrix's answer and reason."""

import pytest

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.resolver import explain
from tests.builders import Conn


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_explain_matches_the_matrix_for_every_item(
    acme: Conn, matrix: Matrix, persona: str
) -> None:
    for item in matrix.manifest.items:
        decision = explain(acme, persona, item.slug)
        cell = matrix.cell(persona, item.slug)
        assert (decision.allowed, decision.reason) == (cell.allowed, cell.reason), item.slug
