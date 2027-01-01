"""The tools an agent may call: `search`, `read_document`, `list_related` (D-048) and
`get_compensation` (D-049).

Each tool takes its identity from `ToolContext`, never from its arguments. The model chooses the
arguments, so none of them can name a user, a group or a role, and unknown arguments are
refused. Every query runs as the app role inside `as_user`, so Row-Level Security decides what a
tool can see (CLAUDE.md rule 1). A document the user may not see and one that doesn't exist get
the same reply, so no tool can confirm that a hidden document exists. `get_compensation` asks
the HR system with the user's own token; HR answers "not allowed" and "no such person" alike.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ntk.acl.identity import as_user
from ntk.agent.hr import HrClient, HrSignedOut, HrUnavailable
from ntk.ingest.embedding import Embedder
from ntk.search.engine import require_app_role, search
from ntk.search.rerank import Reranker
from ntk.seed.org import NAME

JsonDict = dict[str, Any]

NOT_FOUND: JsonDict = {"error": "not_found", "message": "No document you can see has that slug."}

# Keys starting with "_" are for the server (chunk ids for the audit log), never for the model.
INTERNAL = "_"


@dataclass(frozen=True)
class ToolContext:
    """Who is asking, and how to search. Set by the caller from the signed-in user, never by
    the model. `conn` must act as the app role; `groups` narrows to the fresh token's groups."""

    conn: psycopg.Connection[Any]
    user_id: UUID
    embedder: Embedder
    reranker: Reranker | None = None
    groups: Sequence[str] | None = None
    hr: HrClient | None = None  # bound to the user's own token; None: HR isn't connected
    # The signed-in person's username, from their verified token (never from the model): what
    # "me" means in a pay lookup. HR still decides from the token what they may see.
    username: str | None = None


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SearchArgs(_Args):
    query: str = Field(min_length=1, max_length=500, description="what to look for")
    limit: int = Field(default=5, ge=1, le=10, description="how many passages to return")


class ReadArgs(_Args):
    slug: str = Field(pattern=NAME, max_length=200, description="a slug from an earlier result")
    max_chars: int = Field(default=8000, ge=200, le=20000, description="cut the text here")


class RelatedArgs(_Args):
    slug: str = Field(pattern=NAME, max_length=200, description="a slug from an earlier result")
    limit: int = Field(default=10, ge=1, le=20, description="how many items to return")


# The asking person, in a pay lookup: the model can't know their username.
SELF = "me"


class PayArgs(_Args):
    employee: str = Field(
        pattern=NAME,
        max_length=64,
        description=f'the person\'s username, e.g. bob, or "{SELF}" for the asking person',
    )


# --- The tools --------------------------------------------------------------------------------


def search_tool(ctx: ToolContext, args: SearchArgs) -> JsonDict:
    """The passages that best match the query among those the user may see."""
    hits = search(
        ctx.conn,
        ctx.user_id,
        args.query,
        embedder=ctx.embedder,
        reranker=ctx.reranker,
        limit=args.limit,
        groups=ctx.groups,
    )
    return {
        "results": [
            {
                "slug": h.slug,
                "title": h.title,
                "heading": h.heading,
                "lines": f"{h.line_start}-{h.line_end}",
                "text": h.text,
                "_chunk_id": h.chunk_id,
            }
            for h in hits
        ]
    }


READ_SQL = """
SELECT d.slug, d.kind, d.title, d.body,
       ARRAY(SELECT c.id FROM chunk c WHERE c.document_id = d.id ORDER BY c.line_start)
FROM document d
WHERE d.slug = %(slug)s
"""


def read_document(ctx: ToolContext, args: ReadArgs) -> JsonDict:
    """A whole document the user may see, cut at a line end near `max_chars`."""
    require_app_role(ctx.conn)
    with as_user(ctx.conn, ctx.user_id, ctx.groups):
        row = ctx.conn.execute(READ_SQL, {"slug": args.slug}).fetchone()
    if row is None:
        return NOT_FOUND
    slug, kind, title, body, chunk_ids = row
    text, truncated = _cut(body, args.max_chars)
    return {
        "slug": slug,
        "kind": kind,
        "title": title,
        "text": text,
        "truncated": truncated,
        "_chunk_ids": list(chunk_ids),
    }


def _cut(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    end = text.rfind("\n", 0, limit)
    return text[: end if end > 0 else limit], True


# Ticket ids (SEC-208) and slugs (runbook-leaked-credential-response) written in a document.
TICKET_ID = re.compile(r"\b[A-Z][A-Z0-9]{1,6}-\d+\b")
SLUG_LIKE = re.compile(r"\b[a-z0-9]+(?:-[a-z0-9]+)+\b")

RELATED_SQL = """
SELECT slug, title, kind, why FROM (
    SELECT d.slug, d.title, d.kind, 1 AS rank, 'mentioned in it' AS why
    FROM document d
    WHERE d.slug = ANY (%(mentioned)s)
  UNION ALL
    SELECT d.slug, d.title, d.kind, 2, 'mentions it'
    FROM document d
    WHERE d.slug <> %(slug)s AND d.body ~ %(mentions)s
  UNION ALL
    SELECT d.slug, d.title, d.kind, 3, 'same collection'
    FROM document d
    WHERE d.slug <> %(slug)s
      AND starts_with(d.source_uri, %(folder)s)
      AND strpos(substr(d.source_uri, %(after)s), '/') = 0
) related
ORDER BY rank, slug
"""


def list_related(ctx: ToolContext, args: RelatedArgs) -> JsonDict:
    """Documents the user may see that this one mentions, that mention it, or that sit beside
    it in the same collection. Only asks about neighbours of a document the user may see."""
    require_app_role(ctx.conn)
    with as_user(ctx.conn, ctx.user_id, ctx.groups):
        row = ctx.conn.execute(
            "SELECT slug, kind, body, source_uri FROM document WHERE slug = %(slug)s",
            {"slug": args.slug},
        ).fetchone()
        if row is None:
            return NOT_FOUND
        slug, kind, body, source_uri = row
        mentioned = {m.lower() for m in TICKET_ID.findall(body)} | set(SLUG_LIKE.findall(body))
        names = [slug, slug.upper()] if kind == "ticket" else [slug]
        folder = source_uri.rsplit("/", 1)[0] + "/" if source_uri else None  # None: no siblings
        rows = ctx.conn.execute(
            RELATED_SQL,
            {
                "slug": slug,
                "mentioned": sorted(mentioned - {slug}),
                # Slugs match NAME (letters, digits, hyphens): nothing to escape in the pattern.
                "mentions": rf"(^|[^A-Za-z0-9-])({'|'.join(names)})([^A-Za-z0-9-]|$)",
                "folder": folder,
                "after": len(folder) + 1 if folder else 0,
            },
        ).fetchall()
    seen: set[str] = set()
    related = []
    for other, title, other_kind, why in rows:
        if other not in seen:
            seen.add(other)
            related.append({"slug": other, "title": title, "kind": other_kind, "why": why})
    return {"slug": slug, "related": related[: args.limit]}


NO_PAY: JsonDict = {
    "error": "not_found",
    "message": "No pay record you can see for that person.",
}


def get_compensation(ctx: ToolContext, args: PayArgs) -> JsonDict:
    """A person's pay, asked live from HR as the user. Never cached: see `Tool.private`."""
    if ctx.hr is None:
        return {"error": "unavailable", "message": "The HR system isn't connected."}
    try:
        employee = ctx.username if args.employee == SELF and ctx.username else args.employee
        record = ctx.hr.pay(employee)
    except HrSignedOut:
        return {"error": "signin", "message": "HR needs you to sign in again."}
    except HrUnavailable:
        return {"error": "unavailable", "message": "The HR system can't be reached."}
    return NO_PAY if record is None else {"pay": record}


# --- Calling them by name, as a model does -----------------------------------------------------


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[_Args]
    run: Callable[[ToolContext, Any], JsonDict]
    # A private tool's results are personal records (pay): never cached, never kept in chat
    # memory, never written to the audit log. Only the question is recorded.
    private: bool = False

    def spec(self) -> JsonDict:
        """The tool as a model sees it: name, description and a JSON schema of its arguments."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.args.model_json_schema(),
        }


TOOLS: Mapping[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "search",
            "Search the documents, tickets and code you may see. Returns the best passages.",
            SearchArgs,
            search_tool,
        ),
        Tool(
            "read_document",
            "Read a whole document by its slug, to see more than a search passage.",
            ReadArgs,
            read_document,
        ),
        Tool(
            "list_related",
            "List documents linked to one by slug: those it mentions, those mentioning it, "
            "and others in the same collection.",
            RelatedArgs,
            list_related,
        ),
        Tool(
            "get_compensation",
            'Look up one person\'s pay in the HR system, by username, or "me" for the asking '
            "person's own. HR shows only what the asking person may see: their own pay, their "
            "direct reports' (managers), or everyone's (People ops).",
            PayArgs,
            get_compensation,
            private=True,
        ),
    )
}


def call_tool(ctx: ToolContext, name: str, arguments: Mapping[str, Any]) -> JsonDict:
    """Run tool `name` with the model's `arguments` as the context's user.

    An unknown tool or bad arguments give an error result for the model to read, not an
    exception: the model's mistakes shouldn't end the conversation.
    """
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": "unknown_tool", "message": f"No tool named {name!r}."}
    try:
        args = tool.args.model_validate(dict(arguments))
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return {"error": "invalid_arguments", "message": problems}
    return tool.run(ctx, args)
