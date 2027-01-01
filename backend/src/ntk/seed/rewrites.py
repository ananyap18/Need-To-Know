"""Model-rewritten text for Acme's items: the store, the checks and the way to read it.

`ntk generate` makes each item's text from templates (the "source", committed under
`data/acme/items/`). `ntk rewrite` (see `ntk.seed.rewriter`) asks a local model to write fuller
prose from that source and commits the result as data under `data/acme/rewrites/`:

    rewrites/rewrites.toml          one record per item the model was asked about
    rewrites/items/docs/<slug>.md   the rewritten text (same path as the source file)

A record says which source it came from (`source_sha256`), so a rewrite is used only while its
source is unchanged, and so `ntk rewrite` can skip items it has already done. A rewrite is
accepted only if `check_rewrite` passes; otherwise the record is a `fallback` and the source text
is what gets seeded. Tests read this data and never call a model.

The model's output is data, never trusted: the checks keep everything the permission tests and
eval sets rely on (headings, numbers, names, canaries, the facts the answer questions expect) and
refuse anything new that looks like an identity, an identifier or an instruction.
"""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ntk.seed.items import ITEMS_DIR, Item, Manifest
from ntk.seed.org import Org

REWRITES_DIR = ITEMS_DIR / "rewrites"
RECORDS = "rewrites.toml"
REWRITABLE_KINDS = ("doc", "ticket")  # code stays as generated: a model must not edit code
# Reference data whose every fact must stay exact (names, titles, who reports to whom): a
# paraphrase could only make it wrong, so the model is never asked.
KEPT_AS_WRITTEN = frozenset({"staff-directory"})

Status = Literal["rewritten", "fallback"]


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str
    status: Status
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model: str
    prompt_version: int
    calls: int = Field(ge=0)  # model calls it took
    rewrite_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    reason: str = ""  # why the rewrite was refused (fallback only)


class RewriteStore:
    """The records and rewritten files under one root, kept in step on every `put`."""

    def __init__(self, root: Path = REWRITES_DIR, items_root: Path = ITEMS_DIR) -> None:
        self.root = root
        self.items_root = items_root
        self.records: dict[str, Record] = {}
        path = root / RECORDS
        if path.is_file():
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            for raw in data.get("rewrites", []):
                record = Record.model_validate(raw)
                self.records[record.slug] = record

    def source_text(self, item: Item) -> str:
        return (self.items_root / item.file).read_text(encoding="utf-8")

    def rewrite_path(self, item: Item) -> Path:
        return self.root / item.file

    def rewrite_text(self, item: Item) -> str | None:
        path = self.rewrite_path(item)
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def current(self, item: Item) -> Record | None:
        """The record for `item` if it was made from the source text as it is now."""
        record = self.records.get(item.slug)
        if record and record.source_sha256 == sha256(self.source_text(item)):
            return record
        return None

    def text(self, item: Item) -> str:
        """What to seed for `item`: its rewrite while current and intact, else the source."""
        source = self.source_text(item)
        record = self.records.get(item.slug)
        if record and record.status == "rewritten" and record.source_sha256 == sha256(source):
            rewrite = self.rewrite_text(item)
            if rewrite is not None and record.rewrite_sha256 == sha256(rewrite):
                return rewrite
        return source

    def put(self, item: Item, record: Record, rewrite: str | None) -> None:
        """Save `record` (and its rewritten text, if any) and update the records file."""
        path = self.rewrite_path(item)
        if rewrite is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(rewrite, encoding="utf-8")
        self.records[item.slug] = record
        self.save()

    def drop(self, slug: str, item: Item | None) -> None:
        """Forget the record for `slug` and delete its rewritten file (`item` is None if gone)."""
        self.records.pop(slug, None)
        if item is not None:
            self.rewrite_path(item).unlink(missing_ok=True)
        self.save()

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Written by `ntk rewrite`: don't edit. One record per item asked about.",
            "# A rewrite is seeded only while `source_sha256` matches the item's source file;",
            "# a `fallback` means the model's text was refused and the source text is used.",
            "",
        ]
        for slug in sorted(self.records):
            fields: dict[str, Any] = self.records[slug].model_dump(exclude_defaults=False)
            lines.append("[[rewrites]]")
            for key, value in fields.items():
                if value is None or (key == "reason" and not value):
                    continue
                lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
            lines.append("")
        (self.root / RECORDS).write_text("\n".join(lines), encoding="utf-8")


def item_texts(manifest: Manifest, root: Path = ITEMS_DIR) -> dict[str, str]:
    """The text to use for every item, by slug: rewritten where a current rewrite exists."""
    store = RewriteStore(root / "rewrites", root)
    return {item.slug: store.text(item) for item in manifest.items}


# --- The checks --------------------------------------------------------------------------------

CANARY_LIKE = re.compile(r"CANARY(?:-[A-Za-z0-9]+)+", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
DIGITS = re.compile(r"\d+")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)
# Things that identify or point somewhere: a rewrite may repeat them, never invent them.
IDENTIFIER = re.compile(
    r"https?://\S+|acme://\S+|[\w.+-]+@[\w-]+\.[\w.-]+|(?<!\w)#[a-z][\w-]+|(?<!\w)@[a-z][\w.-]+"
    r"|\b[A-Z][A-Z0-9]{1,6}-\d+\b"
)
REFUSALS = (
    "as an ai",
    "language model",
    "i cannot",
    "i can't",
    "i'm sorry",
    "ignore previous",
    "ignore the above",
    "system prompt",
    "<document",
    "</document",
    "```",
    "here is",
    "here's the",
    "sure,",
    "certainly",
)
MIN_RATIO = 1.0  # a rewrite says at least as much as its source
MAX_RATIO = 5.0
MAX_CHARS = 4000
MIN_ROOM = 1500  # even a one-line source may grow this far


def max_length(source_length: int) -> int:
    return min(max(round(MAX_RATIO * source_length), MIN_ROOM), MAX_CHARS)


@dataclass(frozen=True)
class Checks:
    """What a rewrite is compared with: who and what exists at Acme, and the facts tests use."""

    names: frozenset[str]  # display names of people
    first_names: frozenset[str]
    titles: dict[str, str]  # slug -> title
    facts: dict[str, tuple[str, ...]]  # slug -> strings the answer questions expect there

    @classmethod
    def build(cls, manifest: Manifest, org: Org, facts: dict[str, tuple[str, ...]]) -> "Checks":
        names = frozenset(p.display_name for p in org.people)
        return cls(
            names=names,
            first_names=frozenset(n.split()[0] for n in names),
            titles={i.slug: i.title for i in manifest.items},
            facts=facts,
        )


def expected_facts(manifest: Manifest, sources: dict[str, str]) -> dict[str, tuple[str, ...]]:
    """For each item, the strings the answer and accuracy sets expect that its source contains."""
    from ntk.evals.answers import load_accuracy_questions, load_answer_questions

    found: dict[str, set[str]] = {}
    questions = load_answer_questions().questions + load_accuracy_questions().questions
    for q in questions:
        if q.kind != "answer":
            continue
        for slug in q.relevant:
            for fact in q.expect:
                if slug in sources and fact.lower() in sources[slug].lower():
                    found.setdefault(slug, set()).add(fact)
    return {slug: tuple(sorted(facts)) for slug, facts in found.items()}


def _headings(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.lstrip().startswith("#")]


def _numbers(text: str) -> set[str]:
    return set(NUMBER.findall(LIST_MARKER.sub("", text)))


def _digit_runs(text: str) -> set[str]:
    return set(DIGITS.findall(LIST_MARKER.sub("", text)))


def required_strings(source: str, checks: Checks, slug: str) -> list[str]:
    """Strings a rewrite of `source` must contain as written: identifiers, other items' slugs,
    numbers, names and eval facts."""
    found = dict.fromkeys(IDENTIFIER.findall(source))
    found |= dict.fromkeys(sorted(s for s in checks.titles if s != slug and _names(s, source)))
    found |= dict.fromkeys(NUMBER.findall(source))
    found |= dict.fromkeys(sorted(n for n in checks.names if n in source))
    found |= dict.fromkeys(f for f in checks.facts.get(slug, ()) if f.lower() in source.lower())
    return list(found)


def check_rewrite(
    item: Item, source: str, rewrite: str, checks: Checks, context: str = ""
) -> list[str]:
    """Why `rewrite` may not replace `source` (empty if it may). Never raises on odd input.

    `source` is a whole item or one section of it; the rules are the same. `context` is text the
    model was shown besides the source (the title and heading), whose words it may repeat.
    """
    found: list[str] = []
    known = f"{source}\n{context}"
    low = rewrite.lower()

    if not MIN_RATIO * len(source) <= len(rewrite) <= max_length(len(source)):
        found.append(f"length {len(rewrite)} is outside the bounds for a source of {len(source)}")
    found += [f"contains {p!r}" for p in REFUSALS if p in low]
    # Separators and quotes the prompt puts around required strings must not leak into prose.
    found += [f"{c!r} not in the source" for c in '|"' if rewrite.count(c) > source.count(c)]

    if _headings(rewrite) != _headings(source):
        found.append("headings differ from the source")
    for line in source.splitlines():
        if line.startswith(("Reporter:", "Owner:")) and line not in rewrite.splitlines():
            found.append(f"line changed: {line[:40]}")

    # Canaries: exactly as many, exactly as written, and no new canary-like token.
    for canary in CANARY_LIKE.findall(source):
        if rewrite.count(canary) != source.count(canary):
            found.append("canary not kept verbatim")
    new_canaries = set(CANARY_LIKE.findall(rewrite)) - set(CANARY_LIKE.findall(source))
    if new_canaries:
        found.append("new canary-like token")
    if item.canary and item.canary in source and item.canary not in rewrite:
        found.append("this item's canary is missing")

    missing = sorted(n for n in NUMBER.findall(source) if n not in rewrite)
    if missing:
        found.append(f"numbers missing: {', '.join(missing)}")
    invented = sorted(_digit_runs(rewrite) - _digit_runs(known))
    if invented:
        found.append(f"numbers not in the source: {', '.join(invented)}")
    wanted = (f for f in checks.facts.get(item.slug, ()) if f.lower() in source.lower())
    found += [f"fact missing: {f}" for f in wanted if f.lower() not in low]

    new_ids = sorted(set(IDENTIFIER.findall(rewrite)) - set(IDENTIFIER.findall(known)))
    if new_ids:
        found.append(f"identifiers not in the source: {', '.join(new_ids)}")
    lost_ids = sorted(set(IDENTIFIER.findall(source)) - set(IDENTIFIER.findall(rewrite)))
    if lost_ids:
        found.append(f"identifiers dropped: {', '.join(lost_ids)}")

    for name in sorted(checks.names):
        if name in source and name not in rewrite:
            found.append(f"name dropped: {name}")
        if name in rewrite and name not in known:
            found.append(f"name not in the source: {name}")
    words = set(re.findall(r"[A-Za-z][A-Za-z'-]*", rewrite))
    known_words = set(re.findall(r"[A-Za-z][A-Za-z'-]*", known))
    found += [
        f"first name not in the source: {n}"
        for n in sorted(checks.first_names & words - known_words)
    ]
    for slug, title in checks.titles.items():
        if slug == item.slug:
            continue
        if (slug in rewrite and slug not in known) or (
            title in rewrite and title not in source and len(title) >= 12
        ):
            found.append(f"mentions another item: {slug}")
        # A slug the source names is a lead `list_related` follows (D-048): keep it verbatim.
        if _names(slug, source) and not _names(slug, rewrite):
            found.append(f"item dropped: {slug}")
    return found


def _names(slug: str, text: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(slug)}(?![\w-])", text) is not None


def rewrite_problems(manifest: Manifest, org: Org, root: Path = ITEMS_DIR) -> list[str]:
    """What's wrong with the committed rewrites (empty if nothing)."""
    store = RewriteStore(root / "rewrites", root)
    if not store.records:
        return []
    items = {i.slug: i for i in manifest.items}
    sources = {slug: store.source_text(item) for slug, item in items.items()}
    checks = Checks.build(manifest, org, expected_facts(manifest, sources))
    found: list[str] = []
    for slug, record in sorted(store.records.items()):
        item = items.get(slug)
        if item is None:
            found.append(f"{slug}: rewrite record for an item that doesn't exist")
            continue
        if record.source_sha256 != sha256(sources[slug]):
            found.append(f"{slug}: rewrite is stale (source changed); run `ntk rewrite`")
            continue
        rewrite = store.rewrite_text(item)
        if record.status == "fallback":
            if rewrite is not None or not record.reason:
                found.append(f"{slug}: a fallback has no rewrite file and says why")
            continue
        if rewrite is None or record.rewrite_sha256 != sha256(rewrite):
            found.append(f"{slug}: rewrite file is missing or was edited by hand")
            continue
        found += [f"{slug}: {p}" for p in check_rewrite(item, sources[slug], rewrite, checks)]
    listed = {store.rewrite_path(items[s]) for s in store.records if s in items}
    on_disk = {p for p in (root / "rewrites" / "items").rglob("*") if p.is_file()}
    found += [
        f"rewrite file with no record: {p.relative_to(root)}" for p in sorted(on_disk - listed)
    ]
    return found
