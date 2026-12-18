"""HR's own employee directory, read from the org file: who works here and who reports to whom.

Deliberately independent of NeedToKnow's code: the HR system is a different product.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Employee:
    name: str
    display_name: str
    title: str
    manager: str | None
    groups: frozenset[str]
    active: bool


def load_directory(org_file: Path) -> dict[str, Employee]:
    data = tomllib.loads(org_file.read_text(encoding="utf-8"))
    return {
        p["name"]: Employee(
            name=p["name"],
            display_name=p["display_name"],
            title=p["title"],
            manager=p.get("manager"),
            groups=frozenset(p.get("groups", ())),
            active=p.get("status", "active") == "active",
        )
        for p in data["people"]
    }
