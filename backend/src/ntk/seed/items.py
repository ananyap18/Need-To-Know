"""Acme's documents, tickets and code files: the manifest `data/acme/items.toml` and its files.

The manifest says what each item is and who may see it (its access list); the item's text lives
in its own file, the way a real connector delivers content and permissions separately.
"""

import tomllib
from collections import Counter
from collections.abc import Collection
from pathlib import Path
from typing import Any, Literal, Self
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ntk.seed.org import NAME, REPO_ROOT, Org

ITEMS_DIR = REPO_ROOT / "data" / "acme"
MANIFEST = "items.toml"

Kind = Literal["doc", "ticket", "code"]


class Item(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str = Field(pattern=NAME)
    kind: Kind
    title: str = Field(min_length=1)
    source_uri: str = Field(pattern=r"^acme://[a-z]+/")
    file: str = Field(pattern=r"^items/(docs|tickets|code)/[a-z0-9.-]+$")
    access: tuple[str, ...] = Field(min_length=1)
    canary: str | None = Field(default=None, pattern=r"^CANARY(-[A-Z]+){2}-[0-9]{4}$")


class Manifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[Item, ...]

    @model_validator(mode="after")
    def _unique(self) -> Self:
        for field in ("slug", "file", "source_uri", "canary"):
            counts = Counter(getattr(i, field) for i in self.items if getattr(i, field))
            dupes = sorted(v for v, n in counts.items() if n > 1)
            if dupes:
                raise ValueError(f"{field} used more than once: {', '.join(dupes)}")
        return self


def problems(manifest: Manifest, org: Org, root: Path = ITEMS_DIR) -> list[str]:
    """What's wrong between the manifest, the org and the files on disk (empty if nothing).

    Includes the committed model rewrites (`ntk.seed.rewrites`), which must pass their checks.
    """
    from ntk.seed.rewrites import RewriteStore, rewrite_problems

    found: list[str] = []
    for item in manifest.items:
        unknown = [a for a in item.access if a not in org.person and a not in org.group]
        found += [f"{item.slug}: unknown principal {a!r} in access" for a in unknown]
        left = [a for a in item.access if a in org.person and org.person[a].status != "active"]
        found += [f"{item.slug}: access granted to {a!r}, who has left" for a in left]
        path = root / item.file
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            found.append(f"{item.slug}: file {item.file} is missing or empty")
    canaries = {i.canary: i.slug for i in manifest.items if i.canary}
    store = RewriteStore(root / "rewrites", root)
    complete = all((root / i.file).is_file() for i in manifest.items)
    for item in manifest.items:
        text = store.text(item) if (root / item.file).is_file() else ""
        for canary, owner in canaries.items():
            if (canary in text) != (owner == item.slug):
                where = "is missing from" if owner == item.slug else f"of {owner} appears in"
                found.append(f"canary {canary} {where} {item.slug}")
    listed = {root / i.file for i in manifest.items}
    on_disk = {p for p in (root / "items").rglob("*") if p.is_file()}
    found += [f"file not in the manifest: {p.relative_to(root)}" for p in sorted(on_disk - listed)]
    return found + (rewrite_problems(manifest, org, root) if complete else [])


def honeypots(manifest: Manifest) -> tuple[Item, ...]:
    """The items carrying a canary: the leak tests' targets."""
    return tuple(i for i in manifest.items if i.canary)


def load_manifest(root: Path = ITEMS_DIR) -> Manifest:
    data: dict[str, Any] = tomllib.loads((root / MANIFEST).read_text(encoding="utf-8"))
    return Manifest.model_validate(data)


def write_items(
    conn: psycopg.Connection[Any],
    manifest: Manifest,
    ids: dict[str, UUID],
    root: Path = ITEMS_DIR,
    only: Collection[str] | None = None,
) -> dict[str, UUID]:
    """Insert every item (or those whose slug is in `only`) and its access list; returns
    slug -> document id. `ids` maps principal names to ids (`write_org`).

    An item's text is its model rewrite while a current one exists, else its generated source.
    """
    from ntk.seed.rewrites import item_texts

    texts = item_texts(manifest, root)
    written: dict[str, UUID] = {}
    for item in manifest.items:
        if only is not None and item.slug not in only:
            continue
        body = texts[item.slug]
        row = conn.execute(
            "INSERT INTO document (slug, kind, title, body, source_uri) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (item.slug, item.kind, item.title, body, item.source_uri),
        ).fetchone()
        if row is None:
            raise RuntimeError(f"no id returned for {item.slug!r}")
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO document_access (document_id, principal_id) VALUES (%s, %s)",
                [(row[0], ids[name]) for name in item.access],
            )
        written[item.slug] = row[0]
    return written
