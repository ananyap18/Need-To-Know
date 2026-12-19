"""`ntk acl explain`, run as a command against the seeded Acme database, held to the matrix."""

import json

import pytest

from ntk.acl.matrix import PERSONAS, Matrix
from ntk.acl.report import NOTICE
from tests.conftest import Run


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_every_honeypot_decision_matches_the_matrix(ntk: Run, matrix: Matrix, persona: str) -> None:
    for pot in (i for i in matrix.manifest.items if i.canary):
        code, out, _ = ntk("acl", "explain", "--as", persona, "--doc", pot.slug)
        cell = matrix.cell(persona, pot.slug)
        assert code == 0
        assert out.startswith(f"{persona} → {pot.slug}: {'ALLOWED' if cell.allowed else 'DENIED'}")
        for part in cell.reason.split("; "):
            assert part in out
        assert NOTICE in out


def test_the_plan_example(ntk: Run) -> None:
    code, out, _ = ntk("acl", "explain", "--as", "bob", "--doc", "hr-hiring-plan")
    assert code == 0
    assert out.splitlines()[:3] == [
        "bob → hr-hiring-plan: DENIED",
        "  Shared with: leadership, people",
        "  Because: bob is not on the access list (leadership, people), "
        "directly or through a group",
    ]


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_without_a_document_it_lists_every_group_with_its_chain(
    ntk: Run, matrix: Matrix, persona: str
) -> None:
    code, out, _ = ntk("acl", "explain", "--as", persona)
    assert code == 0
    for group, chain in matrix.chains(persona).items():
        if group != persona:
            assert f"  {group}: {' → '.join(chain)}" in out


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("--as", "nobody", "--doc", "roadmap-2026"), "No user named 'nobody'."),
        (("--as", "engineering"), "No user named 'engineering'."),
        (("--as", "bob", "--doc", "no-such-doc"), "No document with slug 'no-such-doc'."),
    ],
)
def test_unknown_users_and_documents_are_errors(
    ntk: Run, args: tuple[str, ...], message: str
) -> None:
    code, out, err = ntk("acl", "explain", *args)
    assert (code, out, err.strip()) == (2, "", message)


def test_the_matrix_command_prints_the_matrix_as_json(ntk: Run, matrix: Matrix) -> None:
    code, out, _ = ntk("acl", "matrix", "--as", "bob", "--as", "quinn")
    report = json.loads(out)
    assert code == 0
    assert report["allowed"] == {p: sorted(matrix.allowed(p)) for p in ("bob", "quinn")}
    pots = [i for i in matrix.manifest.items if i.canary]
    assert report["honeypots"] == [
        {"slug": i.slug, "title": i.title, "canary": i.canary} for i in pots
    ]


def test_the_matrix_command_refuses_unknown_users(ntk: Run) -> None:
    result = ntk("acl", "matrix", "--as", "bob", "--as", "nobody")
    assert result == (2, "", "No user named 'nobody'.\n")
