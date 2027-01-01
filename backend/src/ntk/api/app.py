"""FastAPI application. Run locally: uv run uvicorn ntk.api.app:app --reload

- `GET /health`: liveness only.
- `POST /ask`: a cited answer for the signed-in user, streamed as server-sent events.
- `POST /agent`: the same through the agent (several tool calls; follow-ups with signed history).
- `POST /admin/explain`: why someone can or can't see a document; search admins only.
- `POST /github/webhook`: GitHub's deliveries; a signed, relevant one queues a sync of its org.

`/ask` takes the user's identity only from a verified Keycloak access token, reaches the
database only through the API's own login (which can only act as `ntk_app`, so Row-Level
Security applies), and computes the whole answer before streaming it: citations must be
checked against the complete reply before anything is shown.
"""

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from functools import lru_cache
from typing import Annotated, Any, Literal, NamedTuple

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

import ntk
from ntk.acl.admin import NotAdmin, explain_for_admin
from ntk.acl.resolver import Principal, UnknownDocument, UnknownUser
from ntk.agent.history import MAX_TOKEN, MAX_TURNS, sign, verify
from ntk.agent.hr import Fetch, HrClient, urllib_fetch, wake
from ntk.agent.loop import AgentResult, run_agent
from ntk.agent.tools import ToolContext
from ntk.answer.answer import NO_ANSWER, Answer, Citation, answer
from ntk.api.auth import Identity, InvalidToken, KeyResolver, identity_from, jwks_resolver
from ntk.api.db import DatabaseNotConfigured, connect_app
from ntk.config import Settings, get_settings
from ntk.github.webhook import DELIVERY, MAX_BODY, configured_orgs, org_to_sync, verified
from ntk.ingest.embedding import Embedder, make_embedder
from ntk.llm.models import ChatModel, ModelError, make_model
from ntk.search.rerank import Reranker, make_reranker
from ntk.tracing import setup_tracing

log = logging.getLogger(__name__)
MAX_QUESTION = 2000  # characters
PIECE_WORDS = 8  # words per streamed answer event

Connection = psycopg.Connection[Any]
ConnectionFactory = Callable[[], AbstractContextManager[Connection]]


class Components(NamedTuple):
    """What answering needs besides the database; loaded on the first question."""

    model: ChatModel
    embedder: Embedder
    reranker: Reranker | None


UNAUTHORIZED = HTTPException(
    status_code=401, detail="Invalid or missing token", headers={"WWW-Authenticate": "Bearer"}
)
FORBIDDEN = HTTPException(status_code=403, detail="Not allowed")
UNAVAILABLE = HTTPException(status_code=503, detail="Answers are unavailable right now")
bearer = HTTPBearer(auto_error=False)


class Health(BaseModel):
    """Liveness only: says the process is up, touches no database or model, reveals no data."""

    status: Literal["ok"]
    version: str


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    # Demo only: ask as this persona. Refused unless the server lists the name (NTK_DEMO_VIEW_AS).
    view_as: str | None = Field(default=None, min_length=1, max_length=64)


class AgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    # Earlier turns, as the `turn` events of earlier answers gave them (oldest first).
    history: list[Annotated[str, Field(max_length=MAX_TOKEN)]] = Field(
        default_factory=list, max_length=MAX_TURNS
    )
    view_as: str | None = Field(default=None, min_length=1, max_length=64)


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user: str = Field(min_length=1, max_length=64)
    document: str = Field(min_length=1, max_length=200)


class ExplainedPrincipal(BaseModel):
    name: str
    kind: Literal["user", "group"]
    via: list[str]  # the membership chain from the user to this name

    @classmethod
    def of(cls, p: Principal) -> "ExplainedPrincipal":
        return cls(name=p.name, kind=p.kind, via=list(p.via))


class Explanation(BaseModel):
    """Admin only: names who a document is shared with even when the user can't see it."""

    user: str
    document: str
    allowed: bool
    reason: str
    shared_with: list[str]
    matches: list[ExplainedPrincipal]  # the user's principals on the access list
    acts_as: list[ExplainedPrincipal]  # the user and all their groups, nearest first


def _event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _citation(c: Citation) -> dict[str, object]:
    return {
        "id": c.id,
        "chunk_id": str(c.chunk_id),
        "slug": c.slug,
        "title": c.title,
        "heading": c.heading,
        "line_start": c.line_start,
        "line_end": c.line_end,
    }


def answer_events(result: Answer) -> Iterator[str]:
    """The answer as server-sent events: `answer` pieces, then `citations`, then `done`."""
    words = result.text.split(" ")
    for start in range(0, len(words), PIECE_WORDS):
        piece = " ".join(words[start : start + PIECE_WORDS])
        yield _event("answer", {"text": piece if start == 0 else " " + piece})
    yield _event("citations", [_citation(c) for c in result.citations])
    yield _event("done", {"found": result.found})


def agent_events(result: AgentResult, turn: str | None) -> Iterator[str]:
    """The agent's steps, the answer in pieces, citations, the signed turn, then `done`.

    Steps name the tool and its outcome only: no arguments, so a pay lookup's subject isn't
    echoed either.
    """
    for step in result.steps:
        yield _event(
            "step", {"action": step.action, "outcome": step.outcome, "sources": len(step.sources)}
        )
    words = result.text.split(" ")
    for start in range(0, len(words), PIECE_WORDS):
        piece = " ".join(words[start : start + PIECE_WORDS])
        yield _event("answer", {"text": piece if start == 0 else " " + piece})
    yield _event(
        "citations",
        [
            {"id": c.id, "slug": c.slug, "title": c.title, "private": c.private}
            for c in result.citations
        ],
    )
    if turn is not None:
        yield _event("turn", {"token": turn})
    yield _event("done", {"found": result.found})


def create_app(
    settings: Settings | None = None,
    *,
    resolve_key: KeyResolver | None = None,
    connection: ConnectionFactory | None = None,
    components: Components | None = None,
    hr_fetch: Fetch | None = None,
) -> FastAPI:
    """The app. Tests pass fakes; by default models load on the first question, not at startup."""
    settings = settings or get_settings()
    setup_tracing(settings.ntk_trace, settings.ntk_trace_endpoint)
    app = FastAPI(
        title="NeedToKnow",
        version=ntk.__version__,
        summary="Permission-aware AI search with a built-in leak tester.",
    )
    if hr_fetch is None:
        wake(settings.hr_base_url)  # a hosted HR sleeps when idle; local HR is left alone

    @lru_cache(maxsize=1)
    def default_resolver() -> KeyResolver:
        return jwks_resolver(settings.keycloak_jwks_url)

    @lru_cache(maxsize=1)
    def load_components() -> Components:
        if components is not None:
            return components
        return Components(
            make_model(
                settings.llm_spec(),
                ollama_url=settings.ollama_base_url,
                api_keys=settings.hosted_api_keys(),
            ),
            make_embedder(settings.ntk_embedding_model),
            make_reranker(settings.ntk_reranker),
        )

    def open_connection() -> AbstractContextManager[Connection]:
        return connection() if connection else connect_app(settings)

    def caller(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> Identity:
        if credentials is None:
            raise UNAUTHORIZED
        try:
            return identity_from(
                credentials.credentials,
                resolve_key=resolve_key or default_resolver(),
                issuer=settings.keycloak_issuer,
                audience=settings.ntk_api_audience,
            )
        except InvalidToken:
            raise UNAUTHORIZED from None

    @app.get("/health", tags=["ops"])
    def health() -> Health:
        return Health(status="ok", version=ntk.__version__)

    @app.post("/ask", tags=["answers"])
    def ask(body: AskRequest, who: Annotated[Identity, Depends(caller)]) -> StreamingResponse:
        if body.view_as is not None and body.view_as not in settings.demo_view_as:
            raise FORBIDDEN  # same reply whether the feature is off or the name isn't listed
        try:
            chat, embed, rerank = load_components()
        except (ValueError, ModelError):  # e.g. LLM_MODEL not set
            raise UNAVAILABLE from None
        try:
            with open_connection() as conn:
                row = conn.execute(
                    "SELECT ntk_user_id(%s)", [body.view_as or who.username]
                ).fetchone()
                user_id = row[0] if row else None
                if user_id is None:
                    # Signed in, but not an Acme user: they may see nothing. Same reply as
                    # any other question without an answer.
                    result = Answer(NO_ANSWER, (), False, ())
                else:
                    result = answer(
                        conn,
                        user_id,
                        body.question,
                        embedder=embed,
                        model=chat,
                        reranker=rerank,
                        # Viewing as a persona uses that persona's own memberships; the
                        # caller's token groups describe someone else.
                        groups=None if body.view_as else who.groups,
                        acted_by=who.username if body.view_as else None,
                    )
        except (DatabaseNotConfigured, ModelError, psycopg.OperationalError):
            raise UNAVAILABLE from None
        return StreamingResponse(
            answer_events(result),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/agent", tags=["answers"])
    def agent(
        body: AgentRequest,
        who: Annotated[Identity, Depends(caller)],
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> StreamingResponse:
        if body.view_as is not None and body.view_as not in settings.demo_view_as:
            raise FORBIDDEN  # same reply whether the feature is off or the name isn't listed
        try:
            chat, embed, rerank = load_components()
        except (ValueError, ModelError):
            raise UNAVAILABLE from None
        key = settings.ntk_history_key.get_secret_value()
        # Pay is asked with the caller's own token; viewing as a persona never lends theirs.
        hr = None
        if credentials is not None and body.view_as is None:
            hr = HrClient(settings.hr_base_url, credentials.credentials, hr_fetch or urllib_fetch())
        turn: str | None = None
        try:
            with open_connection() as conn:
                row = conn.execute(
                    "SELECT ntk_user_id(%s)", [body.view_as or who.username]
                ).fetchone()
                user_id = row[0] if row else None
                if user_id is None:  # signed in, but not an Acme user: they may see nothing
                    result = AgentResult(NO_ANSWER, False, (), (), ())
                else:
                    history = [t for t in (verify(h, user_id, key) for h in body.history) if t]
                    ctx = ToolContext(
                        conn,
                        user_id,
                        embed,
                        rerank,
                        groups=None if body.view_as else who.groups,
                        hr=hr,
                        username=who.username,  # HR's token is always theirs
                    )
                    result = run_agent(
                        ctx,
                        body.question,
                        model=chat,
                        history=history,
                        acted_by=who.username if body.view_as else None,
                    )
                    if key:
                        turn = sign(result.turn, user_id, key)
        except (DatabaseNotConfigured, ModelError, psycopg.OperationalError):
            raise UNAVAILABLE from None
        return StreamingResponse(
            agent_events(result, turn),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/admin/explain", tags=["admin"])
    def admin_explain(
        body: ExplainRequest, who: Annotated[Identity, Depends(caller)], response: Response
    ) -> Explanation:
        # No view_as here: lending a persona never lends admin rights.
        response.headers["Cache-Control"] = "no-store"
        try:
            with open_connection() as conn:
                row = conn.execute("SELECT ntk_user_id(%s)", [who.username]).fetchone()
                if row is None or row[0] is None:
                    raise NotAdmin
                decision, principals = explain_for_admin(
                    conn, row[0], body.user, body.document, who.groups
                )
        except NotAdmin:
            # Who probed, never what they asked or their token: the refusal itself isn't audited
            # (its transaction rolls back), so this line is the only trace.
            log.warning("admin explain refused for %s", who.username)
            raise FORBIDDEN from None
        except UnknownUser:
            raise HTTPException(404, f"No user named {body.user!r}") from None
        except UnknownDocument:
            raise HTTPException(404, f"No document with slug {body.document!r}") from None
        except (DatabaseNotConfigured, psycopg.OperationalError):
            raise UNAVAILABLE from None
        return Explanation(
            user=decision.user,
            document=decision.document,
            allowed=decision.allowed,
            reason=decision.reason,
            shared_with=list(decision.access_list),
            matches=[ExplainedPrincipal.of(m) for m in decision.matches],
            acts_as=[ExplainedPrincipal.of(p) for p in principals.values()],
        )

    github_orgs = configured_orgs(settings.github_orgs)

    @app.post("/github/webhook", tags=["connectors"])
    async def github_webhook(request: Request) -> Response:
        """Queue a sync for a signed delivery about a configured org (D-061). Its content
        changes no access: the worker reads the org from GitHub again."""
        secret = settings.github_webhook_secret.get_secret_value()
        if not secret:
            raise HTTPException(404, "Not Found")
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            raise HTTPException(413, "Delivery too large")
        body = b""
        async for piece in request.stream():
            body += piece
            if len(body) > MAX_BODY:
                raise HTTPException(413, "Delivery too large")
        delivery = request.headers.get("x-github-delivery") or ""
        delivery_id = delivery if DELIVERY.match(delivery) else None
        if not verified(secret, body, request.headers.get("x-hub-signature-256")):
            log.warning("unsigned or badly signed GitHub delivery %s", delivery_id)
            raise HTTPException(401, "Bad signature")
        event = request.headers.get("x-github-event") or ""
        try:
            payload = json.loads(body)
        except ValueError:
            raise HTTPException(400, "Not JSON") from None
        org = org_to_sync(event, payload, github_orgs)
        if org is None:  # a ping, or nothing we index
            return Response(status_code=204)

        def queue() -> None:
            with open_connection() as conn:
                conn.execute(
                    "INSERT INTO github_sync_request (org, event, delivery) VALUES (%s, %s, %s)",
                    (org, event, delivery_id),
                )

        try:
            await run_in_threadpool(queue)
        except (DatabaseNotConfigured, psycopg.OperationalError):
            raise UNAVAILABLE from None
        return Response(status_code=202)

    return app


app = create_app()
