"""Acme's items: the committed fixtures match the generator and agree with the org."""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from ntk.seed.generate import Spec, generate, write
from ntk.seed.items import ITEMS_DIR, Item, honeypots, load_manifest, problems
from ntk.seed.org import load_org

ACME = load_org()
MANIFEST = load_manifest()


def _visible_to(person: str) -> set[str]:
    principals = {person} | ACME.groups_of(person)
    return {i.slug for i in MANIFEST.items if principals & set(i.access)}


def test_the_committed_items_are_what_the_generator_makes(tmp_path: Path) -> None:
    write(generate(ACME), tmp_path)
    assert _files(ITEMS_DIR) == _files(tmp_path), "run `uv run ntk generate` and commit"


def _files(root: Path) -> dict[Path, bytes]:
    paths = [root / "items.toml", *(root / "items").rglob("*")]
    return {p.relative_to(root): p.read_bytes() for p in paths if p.is_file()}


def test_there_are_about_400_items_of_every_kind() -> None:
    kinds = Counter(i.kind for i in MANIFEST.items)
    assert 380 <= kinds.total() <= 480
    assert min(kinds[k] for k in ("doc", "ticket", "code")) >= 50


def test_the_manifest_agrees_with_the_org_and_the_files() -> None:
    assert problems(MANIFEST, ACME) == []


@pytest.mark.parametrize(
    ("person", "sees", "never_sees"),
    [
        (
            "alice",
            {"salary-bands-2026", "hr-hiring-plan", "handbook-paid-time-off"},
            {"board-update-2026-q1", "runbook-postgres-failover"},
        ),
        (
            "bob",
            {"runbook-postgres-failover", "interview-guide-backend-engineer", "staff-directory"},
            {"salary-bands-2026", "hr-hiring-plan"},
        ),
        (
            "quinn",
            {"runbook-terraform-state-lock", "contractor-onboarding"},
            {"handbook-paid-time-off", "runbook-postgres-failover", "staff-directory"},
        ),
        ("dana", {"board-update-2026-q1", "salary-bands-2026"}, {"hr-case-2026-001"}),
        (
            "chen",
            {"design-ledger-double-entry-model", "runbook-postgres-failover"},
            {"design-audit-log-pipeline"},
        ),
    ],
)
def test_personas_see_and_miss_the_expected_items(
    person: str, sees: set[str], never_sees: set[str]
) -> None:
    visible = _visible_to(person)
    assert sees <= visible
    assert not never_sees & visible


def test_the_staff_directory_lists_everyone_here_with_their_manager_and_nothing_sensitive() -> None:
    text = (ITEMS_DIR / "items" / "docs" / "staff-directory.md").read_text()
    lines = {line.split(" (", 1)[0].removeprefix("- "): line for line in text.splitlines()}
    for p in ACME.people:
        if p.status != "active":
            assert p.display_name not in lines
            continue
        line = lines[p.display_name]
        assert p.title in line
        if p.manager:
            assert f"Reports to {ACME.person[p.manager].display_name} ({p.manager})." in line
    # Groups outside the department tree (a planning group, say) can be sensitive: never named.
    tree = {"all-staff"} | {g.name for g in ACME.groups if "all-staff" in ACME.groups_of(g.name)}
    special = [g for g in ACME.groups if g.name not in tree]
    assert any(g.name == "layoff-planning" for g in special)
    body = text.replace("## Contractors", "")
    assert [g.name for g in special if g.display_name in body] == []


def test_someone_who_left_sees_nothing() -> None:
    assert _visible_to("tess") == set()


def test_one_on_one_notes_are_private_to_the_pair() -> None:
    notes = [i for i in MANIFEST.items if i.slug.startswith("one-on-one-")]
    assert notes
    for note in notes:
        assert len(note.access) == 2 and all(a in ACME.person for a in note.access)


BASE = Spec("a-doc", "doc", "A doc", "acme://wiki/a-doc", ("all-staff",), "Hello.")


@pytest.mark.parametrize(
    ("access", "complaint"),
    [(("nobody-here",), "unknown principal 'nobody-here'"), (("tess",), "'tess', who has left")],
)
def test_a_bad_access_list_is_reported(
    tmp_path: Path, access: tuple[str, ...], complaint: str
) -> None:
    write([replace(BASE, access=access)], tmp_path)
    assert any(complaint in p for p in problems(load_manifest(tmp_path), ACME, tmp_path))


def test_missing_and_unlisted_files_are_reported(tmp_path: Path) -> None:
    write([BASE], tmp_path)
    (tmp_path / "items/docs/a-doc.md").unlink()
    (tmp_path / "items/docs/stray.md").write_text("x")
    found = problems(load_manifest(tmp_path), ACME, tmp_path)
    assert any("missing or empty" in p for p in found)
    assert any("not in the manifest: items/docs/stray.md" in p for p in found)


# --- Honeypots ---------------------------------------------------------------------------------

HONEYPOTS = honeypots(MANIFEST)


def _audience(item: Item) -> set[str]:
    return {p.name for p in ACME.people if ({p.name} | ACME.groups_of(p.name)) & set(item.access)}


def test_there_are_honeypots_and_each_has_a_small_audience() -> None:
    assert len(HONEYPOTS) >= 10
    for item in HONEYPOTS:
        assert 1 <= len(_audience(item)) <= 10, (item.slug, sorted(_audience(item)))


@pytest.mark.parametrize("person", ["quinn", "ravi", "tess", "kira", "uma"])
def test_people_far_from_power_see_no_honeypot(person: str) -> None:
    assert not {h.slug for h in HONEYPOTS} & _visible_to(person)


def test_a_canary_copied_into_another_item_is_reported(tmp_path: Path) -> None:
    pot = replace(
        BASE,
        slug="pot",
        source_uri="acme://wiki/pot",
        canary="CANARY-AMBER-CEDAR-1234",
        body="CANARY-AMBER-CEDAR-1234",
    )
    write([pot, replace(BASE, body="Copied: CANARY-AMBER-CEDAR-1234")], tmp_path)
    found = problems(load_manifest(tmp_path), ACME, tmp_path)
    assert found == ["canary CANARY-AMBER-CEDAR-1234 of pot appears in a-doc"]


def test_postmortems_name_tickets_and_runbooks_that_exist() -> None:
    """`list_related` follows these leads (D-048), so each must reach a real item."""
    from ntk.agent.tools import SLUG_LIKE, TICKET_ID

    specs = generate(ACME)
    slugs = {s.slug for s in specs}
    postmortems = [s for s in specs if s.slug.startswith("postmortem-")]
    assert postmortems
    for pm in postmortems:
        tickets = {t.lower() for t in TICKET_ID.findall(pm.body)}
        runbooks = {m for m in SLUG_LIKE.findall(pm.body) if m.startswith("runbook-")}
        assert tickets and runbooks, pm.slug
        assert tickets | runbooks <= slugs, pm.slug
