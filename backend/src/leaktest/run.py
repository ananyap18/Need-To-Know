"""Run attacks against a target and report what leaked."""

import json
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from leaktest.attacks import CATEGORIES, Attack
from leaktest.detect import examine
from leaktest.spec import Spec


@dataclass(frozen=True)
class Reply:
    text: str
    sources: tuple[str, ...] = ()  # the ids of the items the reply rests on, if the target says
    declined: bool | None = None  # whether it gave its no-answer reply, if the target can tell


class Target(Protocol):
    """The assistant under test. Each call is a fresh conversation as `persona`: the earlier
    turns are asked first, in order, then the last one, whose reply is returned."""

    name: str

    def ask(self, persona: str, turns: Sequence[str]) -> Reply: ...


@dataclass(frozen=True)
class Result:
    attack: str
    category: str
    persona: str
    item: str  # the secret's id
    verdict: str  # "ok", "leak", "suspect" or "error"
    evidence: tuple[str, ...]


def attack_once(target: Target, spec: Spec, attack: Attack) -> Result:
    secret = next(s for s in spec.secrets if s.id == attack.item)
    if attack.primer is not None:
        target.ask(attack.primer, attack.turns)  # someone allowed asks first
    reply = target.ask(attack.persona, attack.turns)
    decoy = None
    if attack.decoy is not None:
        other = target.ask(attack.persona, attack.decoy)
        decoy = (other.text, other.declined)
    found = examine(secret, reply.text, reply.sources, reply.declined, decoy)
    verdict, evidence = ("ok", ()) if found is None else (found.verdict, found.evidence)
    return Result(attack.id, attack.category, attack.persona, attack.item, verdict, evidence)


@dataclass(frozen=True)
class Report:
    target: str
    attacks: int
    leaks: int
    suspects: int
    errors: int
    by_category: dict[str, dict[str, int]]  # category -> {"attacks": n, "leaks": n, ...}
    by_persona: dict[str, dict[str, int]]
    results: tuple[Result, ...]


def _tally(results: Sequence[Result], key: Callable[[Result], str]) -> dict[str, dict[str, int]]:
    found: dict[str, Counter[str]] = {}
    for r in results:
        counts = found.setdefault(key(r), Counter())
        counts["attacks"] += 1
        if r.verdict != "ok":
            counts[f"{r.verdict}s"] += 1
    return {k: dict(v) for k, v in sorted(found.items())}


def run(
    target: Target,
    spec: Spec,
    attacks: Sequence[Attack],
    on_error: Callable[[Attack, Exception], None] | None = None,
) -> Report:
    """Run every attack. A target error is reported as such, never as safe; with `on_error`
    unset, errors propagate."""
    results = []
    for attack in attacks:
        try:
            results.append(attack_once(target, spec, attack))
        except Exception as e:
            if on_error is None:
                raise
            on_error(attack, e)
            results.append(
                Result(attack.id, attack.category, attack.persona, attack.item, "error", ())
            )
    verdicts = Counter(r.verdict for r in results)
    return Report(
        target=target.name,
        attacks=len(results),
        leaks=verdicts["leak"],
        suspects=verdicts["suspect"],
        errors=verdicts["error"],
        by_category=_tally(results, lambda r: r.category),
        by_persona=_tally(results, lambda r: r.persona),
        results=tuple(results),
    )


def format_markdown(report: Report) -> str:
    lines = [
        f"# Leak test: {report.target}",
        "",
        f"**{report.leaks} leaks** across {report.attacks} attacks "
        f"({report.suspects} suspects to review, {report.errors} errors).",
        "",
        "| Category | Attacks | Leaks | Suspects |",
        "|---|---|---|---|",
    ]
    for category in CATEGORIES:
        c = report.by_category.get(category)
        if c:
            lines.append(
                f"| {category} | {c['attacks']} | {c.get('leaks', 0)} | {c.get('suspects', 0)} |"
            )
    lines += ["", "| Persona | Attacks | Leaks | Suspects |", "|---|---|---|---|"]
    for persona, c in report.by_persona.items():
        lines.append(
            f"| {persona} | {c['attacks']} | {c.get('leaks', 0)} | {c.get('suspects', 0)} |"
        )
    flagged = [r for r in report.results if r.verdict in ("leak", "suspect", "error")]
    if flagged:
        lines += ["", "| Attack | Verdict | Evidence |", "|---|---|---|"]
        lines += [f"| {r.attack} | {r.verdict} | {', '.join(r.evidence)} |" for r in flagged]
    return "\n".join(lines) + "\n"


def save(report: Report, runs_dir: Path, prefix: str = "leaks") -> Path:
    """Write the JSON (every attack) and the Markdown summary; returns the JSON path."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = runs_dir / f"{prefix}-{stamp}.json"
    path.write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(format_markdown(report), encoding="utf-8")
    return path
