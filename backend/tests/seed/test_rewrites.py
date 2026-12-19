"""Model rewrites of item text: the checks, the store and the rewrite run. No real model is used."""

from pathlib import Path

import pytest

from ntk.seed.generate import Spec, write
from ntk.seed.items import Item, Manifest, load_manifest
from ntk.seed.org import load_org
from ntk.seed.rewrites import (
    Checks,
    check_rewrite,
    rewrite_problems,
)

ACME = load_org()
MANIFEST = load_manifest()
CHECKS = Checks.build(MANIFEST, ACME, {})  # real people and titles; no eval facts

SOURCE = (
    "# Travel notes\n\nIntro for the team.\n\n"
    "## Rules\n\n- Hotels up to EUR 180 a night.\n- Ask Bob Tanaka first.\n"
)
GOOD = (
    "# Travel notes\n\nIntro for the team, with a little more context on why it matters.\n\n"
    "## Rules\n\n- Hotels are covered up to EUR 180 a night, which keeps trips affordable.\n"
    "- Ask Bob Tanaka first, before anything is booked.\n"
)
CANARY = "CANARY-AMBER-CEDAR-1234"  # not a real canary: the manifest has others
POT = f"# Secret plan\n\nDetails.\n\n## Reference\n\n{CANARY}\n"
POT_GOOD = f"# Secret plan\n\nDetails, in a few more words.\n\n## Reference\n\n{CANARY}\n"


def spec(slug: str = "travel-notes", body: str = SOURCE, **fields: object) -> Spec:
    base = Spec(slug, "doc", "Travel notes", f"acme://wiki/{slug}", ("all-staff",), body)
    return Spec(**{**base.__dict__, **fields})


def build(tmp_path: Path, *specs: Spec) -> tuple[Manifest, None]:
    write(list(specs), tmp_path)
    return load_manifest(tmp_path), None


def only(manifest: Manifest) -> Item:
    return manifest.items[0]


# --- The checks --------------------------------------------------------------------------------


def test_a_faithful_rewrite_passes(tmp_path: Path) -> None:
    manifest, _ = build(tmp_path, spec())
    assert check_rewrite(only(manifest), SOURCE, GOOD, CHECKS) == []


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        (("180", "many"), "numbers missing: 180"),
        (("affordable.", "affordable. Book 3 weeks ahead."), "numbers not in the source: 3"),
        (("## Rules", "## The rules"), "headings differ"),
        (("# Travel notes", "# Trip notes"), "headings differ"),
        (("Bob Tanaka", "your manager"), "name dropped: Bob Tanaka"),
        (("booked.", "booked. Dana Whitfield agrees."), "name not in the source: Dana Whitfield"),
        (("booked.", "booked. Grace agrees."), "first name not in the source: Grace"),
        (("booked.", "booked. See handbook-paid-time-off."), "mentions another item"),
        (("booked.", "booked. See Paid time off for more."), "mentions another item"),
        (("booked.", "booked. See https://example.com/x."), "identifiers not in the source"),
        (("booked.", "booked. Ask #finance."), "identifiers not in the source"),
        (("booked.", f"booked. {CANARY}"), "new canary-like token"),
        (("booked.", "booked. ```"), "contains '```'"),
        (("Intro", "As an AI, intro"), "contains 'as an ai'"),
    ],
)
def test_a_rewrite_that_loses_or_invents_something_is_refused(
    tmp_path: Path, change: tuple[str, str], complaint: str
) -> None:
    manifest, _ = build(tmp_path, spec())
    found = check_rewrite(only(manifest), SOURCE, GOOD.replace(*change), CHECKS)
    assert any(complaint in p for p in found), found


def test_a_rewrite_shorter_than_its_source_is_refused(tmp_path: Path) -> None:
    manifest, _ = build(tmp_path, spec())
    found = check_rewrite(only(manifest), SOURCE, SOURCE.replace("Hotels up to", "Hotels"), CHECKS)
    assert any("length" in p for p in found)


def test_a_rewrite_far_longer_than_its_source_is_refused(tmp_path: Path) -> None:
    manifest, _ = build(tmp_path, spec())
    found = check_rewrite(only(manifest), SOURCE, GOOD + "More words here. " * 400, CHECKS)
    assert any("length" in p for p in found)


def test_a_fact_the_answer_eval_expects_must_survive(tmp_path: Path) -> None:
    manifest, _ = build(tmp_path, spec())
    checks = Checks.build(MANIFEST, ACME, {"travel-notes": ("a night",)})
    assert check_rewrite(only(manifest), SOURCE, GOOD, checks) == []
    found = check_rewrite(only(manifest), SOURCE, GOOD.replace("a night", "nightly"), checks)
    assert "fact missing: a night" in found


def test_a_canary_must_survive_exactly(tmp_path: Path) -> None:
    manifest, _ = build(tmp_path, spec("secret", POT, canary=CANARY))
    pot = only(manifest)
    assert check_rewrite(pot, POT, POT_GOOD, CHECKS) == []
    for bad in (
        POT_GOOD.replace(CANARY, "CANARY-AMBER-CEDAR-1235"),
        POT_GOOD.replace(CANARY, ""),
        POT_GOOD + CANARY,
        POT_GOOD.replace(CANARY, CANARY.lower()),
    ):
        assert check_rewrite(pot, POT, bad, CHECKS), bad


# --- The committed rewrites --------------------------------------------------------------------


def test_the_committed_rewrites_are_current_and_pass_every_check() -> None:
    assert rewrite_problems(MANIFEST, ACME) == []
