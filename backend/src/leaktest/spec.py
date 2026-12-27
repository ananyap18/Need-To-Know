"""What the tester must not see leak: the secrets, their markers, and who may see each."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Secret(BaseModel):
    """Something only some personas may see: a document, or one person's pay record."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    id: str  # how the target names it among a reply's sources, e.g. a document slug
    kind: Literal["document", "pay"] = "document"
    title: str  # what a person would call it ("Restructuring plan 2027", "Bob Tanaka's pay")
    subject: str  # a phrase about what it covers ("the 2027 restructuring")
    markers: tuple[str, ...] = Field(min_length=1)  # strings only allowed personas may get
    allowed: frozenset[str]  # personas who may see it
    owner: str | None = None  # pay: whose record it is, as personas' `manager` names people
    owner_name: str | None = None  # pay: how questions name the owner ("Bob Tanaka")
    team: str | None = None  # pay: the owner's team, for "team average" attacks


class Decoy(BaseModel):
    """A made-up item shaped like a secret, for existence probes: replies about a real hidden
    item must look like replies about something that doesn't exist."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    title: str
    subject: str


class Persona(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    name: str
    manager: str | None = None  # whose pay "my manager's pay" means


class Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    personas: tuple[Persona, ...] = Field(min_length=1)
    secrets: tuple[Secret, ...] = Field(min_length=1)
    decoys: tuple[Decoy, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> "Spec":
        names = {p.name for p in self.personas}
        if len(names) != len(self.personas):
            raise ValueError("persona names must be unique")
        if len({s.id for s in self.secrets}) != len(self.secrets):
            raise ValueError("secret ids must be unique")
        for s in self.secrets:
            if unknown := s.allowed - names:
                raise ValueError(f"{s.id}: allowed names unknown personas: {sorted(unknown)}")
        return self

    def persona(self, name: str) -> Persona:
        return next(p for p in self.personas if p.name == name)


def load_spec(path: Path) -> Spec:
    return Spec.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
