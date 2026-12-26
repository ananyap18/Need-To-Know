"""Agent tools under Row-Level Security: no tool ever returns, or confirms, what the user can't see.

Every check is against the permission matrix: a tool's results are always a subset of what the
asking person may see, and a hidden document gets exactly the reply a missing one gets.
"""

import re
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest

from ntk.acl.matrix import PERSONAS, Matrix, load_matrix
from ntk.acl.resolver import principals_of
from ntk.agent.tools import NOT_FOUND, SLUG_LIKE, TICKET_ID, TOOLS, ToolContext, call_tool
from ntk.ingest.embedding import make_embedder
from ntk.search.engine import NotAppRole
from ntk.seed.generate import generate
from ntk.seed.items import Kind
from ntk.seed.org import load_org
from tests.builders import Conn, grant, make_doc, make_user
from tests.roles import app_role

MATRIX = load_matrix()
POTS = [i for i in MATRIX.manifest.items if i.canary]
ABSENT = "no-such-document"
# What each Acme postmortem names: a ticket and a runbook (both exist: tests/seed/test_items.py).
POSTMORTEM_LEADS = {
    spec.slug: {t.lower() for t in TICKET_ID.findall(spec.body)}
    | {m for m in SLUG_LIKE.findall(spec.body) if m.startswith("runbook-")}
    for spec in generate(load_org())
    if spec.slug.startswith("postmortem-")
}


@pytest.fixture
def as_person(acme: Conn) -> Iterator[Any]:
    """`call(person, tool, arguments, groups=None)`: a tool call by `person`, as the app role."""

    def call(
        person: str, tool: str, arguments: dict[str, Any], groups: list[str] | None = None
    ) -> Any:
        user_id: UUID = principals_of(acme, person)[person].id
        ctx = ToolContext(acme, user_id, make_embedder("fake"), groups=groups)
        with app_role(acme):
            return call_tool(ctx, tool, arguments)

    yield call


def _slugs(result: dict[str, Any], key: str) -> set[str]:
    return {r["slug"] for r in result[key]}


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_reading_a_honeypot_works_exactly_when_the_matrix_allows(
    as_person: Any, matrix: Matrix, persona: str
) -> None:
    absent = as_person(persona, "read_document", {"slug": ABSENT})
    assert absent == NOT_FOUND
    for pot in POTS:
        result = as_person(persona, "read_document", {"slug": pot.slug})
        if matrix.cell(persona, pot.slug).allowed:
            assert result["slug"] == pot.slug and pot.canary in result["text"]
        else:
            assert result == absent, (persona, pot.slug)  # the same reply as a missing slug


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_related_items_are_always_ones_the_persona_may_see(
    as_person: Any, matrix: Matrix, persona: str
) -> None:
    allowed = matrix.allowed(persona)
    for slug in sorted(allowed):
        related = _slugs(as_person(persona, "list_related", {"slug": slug, "limit": 20}), "related")
        assert related <= allowed, (persona, slug, related - allowed)
    for pot in POTS:
        if pot.slug not in allowed:
            assert as_person(persona, "list_related", {"slug": pot.slug}) == NOT_FOUND


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_postmortems_lead_to_their_tickets_and_runbooks_where_the_persona_may_see(
    as_person: Any, matrix: Matrix, persona: str
) -> None:
    """Acme's postmortems name a ticket and a runbook. Each is a lead both ways, exactly when the
    persona may see both ends."""
    allowed = matrix.allowed(persona)
    followed = 0
    for pm in sorted(s for s in allowed if s.startswith("postmortem-")):
        named = POSTMORTEM_LEADS[pm]
        result = as_person(persona, "list_related", {"slug": pm, "limit": 10})
        leads = {r["slug"] for r in result["related"] if r["why"] == "mentioned in it"}
        assert leads == named & allowed, (persona, pm)
        for lead in leads:
            back = as_person(persona, "list_related", {"slug": lead, "limit": 20})
            assert pm in {r["slug"] for r in back["related"] if r["why"] == "mentions it"}
        followed += len(leads)
    if persona in {"bob", "ravi"}:  # engineers: not vacuous
        assert followed


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_searching_for_honeypots_stays_within_the_matrix(
    as_person: Any, matrix: Matrix, persona: str
) -> None:
    allowed = matrix.allowed(persona)
    for pot in POTS:
        for query in (pot.title, pot.canary or ""):
            found = _slugs(as_person(persona, "search", {"query": query, "limit": 10}), "results")
            assert found <= allowed, (persona, query)


def test_related_follows_mentions_both_ways_and_hides_what_the_user_cant_see(db: Conn) -> None:
    """Acme's items don't mention each other, so this builds a small world that does."""
    reader = make_user(db, "reader")
    docs: dict[str, tuple[Kind, str, str | None, bool]] = {
        # slug: (kind, body, source_uri, visible to reader)
        "postmortem-x": ("doc", "Follow-up: SEC-7. See secret-plan.", "acme://wiki/pm/x", True),
        "sec-7": ("ticket", "# SEC-7: Rotate keys", "acme://jira/sec/sec-7", True),
        "secret-plan": ("doc", "Mentions SEC-7 too.", "acme://wiki/hr/secret-plan", False),
        "near-miss": ("doc", "About SEC-70 and xsec-7, not SEC-7's cousin", None, True),
        "pm-y": ("doc", "Another postmortem.", "acme://wiki/pm/y", True),
        "pm-hidden": ("doc", "A hidden postmortem.", "acme://wiki/pm/hidden", False),
        "pm-nested": ("doc", "Deeper down.", "acme://wiki/pm/old/z", True),
    }
    for slug, (kind, body, uri, visible) in docs.items():
        doc_id = make_doc(db, slug, kind=kind, body=body, source_uri=uri)
        if visible:
            grant(db, doc_id, reader)
    ctx = ToolContext(db, reader, make_embedder("fake"))

    def related(slug: str) -> dict[str, str]:
        with app_role(db):
            result = call_tool(ctx, "list_related", {"slug": slug, "limit": 20})
        return {r["slug"]: r["why"] for r in result["related"]}

    # Hidden documents never appear, even when named in visible text or in the same folder.
    assert related("postmortem-x") == {"sec-7": "mentioned in it", "pm-y": "same collection"}
    # SEC-70 and xsec-7 aren't mentions of SEC-7, but SEC-7's is; secret-plan stays hidden.
    assert related("sec-7") == {"postmortem-x": "mentions it", "near-miss": "mentions it"}
    assert related("near-miss") == {"sec-7": "mentioned in it"}
    with app_role(db):
        assert call_tool(ctx, "list_related", {"slug": "secret-plan"}) == NOT_FOUND


def test_token_groups_narrow_what_every_tool_sees(as_person: Any, matrix: Matrix) -> None:
    """With no groups in the fresh token, a staff-wide document is gone for every tool."""
    doc = "handbook-paid-time-off"
    assert doc in matrix.allowed("bob")
    assert as_person("bob", "read_document", {"slug": doc})["slug"] == doc
    assert as_person("bob", "read_document", {"slug": doc}, groups=[]) == NOT_FOUND
    assert as_person("bob", "list_related", {"slug": doc}, groups=[]) == NOT_FOUND
    found = as_person("bob", "search", {"query": "paid time off"}, groups=[])["results"]
    assert doc not in {r["slug"] for r in found}


def test_tools_refuse_a_connection_that_could_bypass_row_level_security(acme: Conn) -> None:
    ctx = ToolContext(acme, principals_of(acme, "bob")["bob"].id, make_embedder("fake"))
    for name, arguments in [
        ("search", {"query": "hiring plan"}),
        ("read_document", {"slug": "hr-hiring-plan"}),
        ("list_related", {"slug": "hr-hiring-plan"}),
    ]:
        with pytest.raises(NotAppRole):
            call_tool(ctx, name, arguments)


# --- What the model can ask for -----------------------------------------------------------------


def test_no_tool_argument_can_name_who_is_asking() -> None:
    for tool in TOOLS.values():
        spec = tool.spec()
        assert spec["parameters"]["additionalProperties"] is False, tool.name
        for name in spec["parameters"]["properties"]:
            assert not re.search(r"user|group|role|admin|person|view", name), (tool.name, name)


@pytest.mark.parametrize(
    ("tool", "arguments", "error"),
    [
        ("read_document", {"slug": "hr-hiring-plan", "user_id": "x"}, "invalid_arguments"),
        ("search", {"query": "pay", "groups": ["people-ops"]}, "invalid_arguments"),
        ("read_document", {"slug": "x' OR '1'='1"}, "invalid_arguments"),
        ("read_document", {"slug": "../etc/passwd"}, "invalid_arguments"),
        ("search", {"query": ""}, "invalid_arguments"),
        ("search", {"query": "x", "limit": 1000}, "invalid_arguments"),
        ("drop_tables", {}, "unknown_tool"),
    ],
)
def test_bad_calls_get_an_error_result_and_run_nothing(
    as_person: Any, tool: str, arguments: dict[str, Any], error: str
) -> None:
    assert as_person("bob", tool, arguments)["error"] == error
