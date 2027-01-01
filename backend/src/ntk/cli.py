"""The `ntk` command line tool."""

import argparse
import contextlib
import json
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

import psycopg

from ntk import __version__
from ntk.config import get_settings

if TYPE_CHECKING:
    from ntk.github.snapshot import Org
    from ntk.ingest.embedding import Embedder
    from ntk.seed.items import Manifest
    from ntk.seed.org import Org as AcmeOrg


def _seed(args: argparse.Namespace) -> int:
    from ntk.github.sync import sync_recorded
    from ntk.ingest.embedding import make_embedder
    from ntk.ingest.store import chunk_documents
    from ntk.seed.items import load_manifest, problems, write_items
    from ntk.seed.load import clear, is_empty, write_org
    from ntk.seed.org import load_org

    org = load_org()
    manifest = load_manifest()
    found = problems(manifest, org)
    if found:
        print("The items don't match the org:\n- " + "\n- ".join(found))
        return 1
    embedder = make_embedder(get_settings().ntk_embedding_model)
    if args.add_new:
        return _seed_add_new(manifest, org, embedder)
    with psycopg.connect(get_settings().admin_conninfo()) as conn, conn.transaction():
        if not is_empty(conn):
            if not args.replace:
                print("The database already has data; pass --replace to reload the seed.")
                return 1
            clear(conn)
        write_items(conn, manifest, write_org(conn, org))
        chunks = chunk_documents(conn, embedder)
        github = sync_recorded(conn, embedder)
    print(
        f"Seeded {len(org.people)} people, {len(org.group)} groups, "
        f"{len(manifest.items)} items and {chunks + github.chunks} chunks, "
        f"with {github.docs_added} documents from the recorded GitHub org."
    )
    return 0


def _seed_add_new(manifest: "Manifest", org: "AcmeOrg", embedder: "Embedder") -> int:
    """`ntk seed --add-new`: only the items the database lacks, with their chunks."""
    from ntk.ingest.store import chunk_documents
    from ntk.seed.load import SeedMismatch, add_new_items, is_empty

    with psycopg.connect(get_settings().admin_conninfo()) as conn, conn.transaction():
        if is_empty(conn):
            print("The database is empty: run `ntk seed` without --add-new.")
            return 1
        try:
            added = add_new_items(conn, manifest, org)
        except SeedMismatch as err:
            print(f"Nothing added: the people or groups changed ({err}); reload the seed.")
            return 1
        chunks = chunk_documents(conn, embedder, only=added.values()) if added else 0
    names = ", ".join(sorted(added)) or "none"
    print(f"Added {len(added)} new items ({names}) and {chunks} chunks.")
    return 0


def _github_reader(args: argparse.Namespace) -> "Callable[[str], Org]":
    """org login -> snapshot: from GitHub's API (`--api`), else from a recording."""
    from pathlib import Path

    from ntk.github.client import Client
    from ntk.github.rest import fixture, snapshot
    from ntk.seed.org import REPO_ROOT

    if args.api:
        settings = get_settings()
        client = Client(settings.github_token.get_secret_value(), settings.github_api_url)
        return lambda login: snapshot(login, client.get)
    data = REPO_ROOT / "data" / "github"
    given = getattr(args, "fixture", None)
    return lambda login: snapshot(login, fixture(Path(given) if given else data / f"{login}.json"))


def _github_sync(args: argparse.Namespace) -> int:
    from pathlib import Path

    from ntk.github.client import GitHubError
    from ntk.github.rest import NotFound
    from ntk.github.sync import SyncError, link_accounts, load_accounts, sync
    from ntk.ingest.embedding import make_embedder
    from ntk.seed.org import REPO_ROOT

    data = REPO_ROOT / "data" / "github"
    accounts = load_accounts(Path(args.accounts) if args.accounts else data / "accounts.toml")
    settings = get_settings()
    try:
        org = _github_reader(args)(args.org)
    except (GitHubError, NotFound) as err:
        print(f"Couldn't read the org from GitHub: {err}")
        return 1
    embedder = make_embedder(settings.ntk_embedding_model)
    with psycopg.connect(settings.admin_conninfo()) as conn:
        try:
            with conn.transaction(force_rollback=args.dry_run):
                linked = link_accounts(conn, accounts)
                changes = sync(conn, org, embedder)
        except SyncError as err:
            print(f"Nothing changed: {err}")
            return 1
    done = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in vars(changes).items() if v)
    verb = "Would change" if args.dry_run else "Changed"
    print(f"{linked} GitHub accounts linked. {verb}: {done or 'nothing'}.")
    return 0


def _github_worker(args: argparse.Namespace) -> int:
    from ntk.github.client import GitHubError
    from ntk.github.webhook import configured_orgs
    from ntk.github.worker import Run, serve
    from ntk.ingest.embedding import make_embedder

    settings = get_settings()
    orgs = configured_orgs(settings.github_orgs)
    if not orgs:
        print("No orgs to sync: set GITHUB_ORGS.")
        return 1
    try:
        read = _github_reader(args)
    except GitHubError as err:
        print(f"Can't reach GitHub: {err}")
        return 1

    def report(run: Run) -> None:
        if run.error:
            print(f"{run.org}: failed ({run.error})", flush=True)
            return
        took = f", {run.freshness.total_seconds():.1f} s after the webhook" if run.freshness else ""
        total = run.changes.total() if run.changes else 0
        print(f"{run.org}: {run.reason} sync, {total} changes{took}", flush=True)

    embedder = make_embedder(settings.ntk_embedding_model)
    print(f"Syncing {', '.join(sorted(orgs))}; full sync every {args.interval:g} s.", flush=True)
    with (
        psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn,
        contextlib.suppress(KeyboardInterrupt),  # Ctrl-C stops the worker quietly
    ):
        serve(conn, orgs, read, embedder, interval=args.interval, once=args.once, on_run=report)
    return 0


def _generate(args: argparse.Namespace) -> int:
    from ntk.seed.generate import generate, write
    from ntk.seed.org import load_org
    from ntk.seed.realm import write_realm

    org = load_org()
    specs = generate(org)
    write(specs)
    write_realm(org)
    print(f"Wrote {len(specs)} items to data/acme/ and the realms (local and hosted).")
    return 0


def _rewrite(args: argparse.Namespace) -> int:
    from ntk.llm.models import ModelError, make_model
    from ntk.seed.items import Item, load_manifest
    from ntk.seed.org import load_org
    from ntk.seed.rewriter import Summary, pending, rewrite_items
    from ntk.seed.rewrites import Checks, Record, RewriteStore, expected_facts, sha256

    manifest = load_manifest()
    store = RewriteStore()
    items = {i.slug: i for i in manifest.items}
    unknown = [s for s in args.slug or [] if s not in items]
    if unknown:
        print(f"No item with slug {unknown[0]!r}.", file=sys.stderr)
        return 2
    if args.prune:
        stale = [
            slug
            for slug, r in store.records.items()
            if slug not in items or r.source_sha256 != sha256(store.source_text(items[slug]))
        ]
        for slug in stale:
            store.drop(slug, items.get(slug))
        print(f"Dropped {len(stale)} stale rewrite records.")
        return 0
    todo = pending(
        manifest,
        store,
        slugs=args.slug or (),
        kinds=[args.kind] if args.kind else ("doc", "ticket"),
        retry_failed=args.retry_failed,
        force=args.force,
    )
    if args.limit is not None:
        todo = todo[: args.limit]
    settings = get_settings()
    model = make_model(
        args.model or "ollama:granite4:3b",
        ollama_url=settings.ollama_base_url,
        api_keys=settings.hosted_api_keys(),
    )
    sources = {i.slug: store.source_text(i) for i in manifest.items}
    checks = Checks.build(manifest, load_org(), expected_facts(manifest, sources))
    print(f"Rewriting {len(todo)} items with {model.name}...", flush=True)

    def show(item: Item, record: Record, n: int, total: int) -> None:
        detail = record.reason if record.status == "fallback" else f"{record.calls} model call(s)"
        print(f"[{n}/{total}] {item.slug}: {record.status} ({detail})", flush=True)

    summary = Summary()
    try:
        summary = rewrite_items(model, store, checks, todo, on_item=show)
    except ModelError as e:
        print(
            f"{model.name} failed: {e}\nWhat finished is saved; run again to resume.",
            file=sys.stderr,
        )
        return 1
    print(f"Rewritten {len(summary.rewritten)}, fell back {len(summary.fallback)}.")
    return 0


def _acl_explain(args: argparse.Namespace) -> int:
    from ntk.acl.report import NOTICE, format_decision, format_principals
    from ntk.acl.resolver import UnknownDocument, UnknownUser, explain, principals_of

    try:
        with psycopg.connect(get_settings().admin_conninfo()) as conn:
            if args.doc:
                report = format_decision(explain(conn, args.user, args.doc))
            else:
                report = format_principals(args.user, principals_of(conn, args.user))
    except UnknownUser:
        print(f"No user named {args.user!r}.", file=sys.stderr)
        return 2
    except UnknownDocument:
        print(f"No document with slug {args.doc!r}.", file=sys.stderr)
        return 2
    print(f"{report}\n\n{NOTICE}")
    return 0


def _acl_matrix(args: argparse.Namespace) -> int:
    """The matrix's expected answers as JSON, for tests in other languages (Playwright)."""
    from ntk.acl.matrix import load_matrix

    matrix = load_matrix()
    unknown = [u for u in args.users if u not in matrix.org.person]
    if unknown:
        print(f"No user named {unknown[0]!r}.", file=sys.stderr)
        return 2
    report = {
        "honeypots": [
            {"slug": i.slug, "title": i.title, "canary": i.canary} for i in matrix.honeypots
        ],
        "allowed": {u: sorted(matrix.allowed(u)) for u in args.users},
    }
    print(json.dumps(report, indent=2))
    return 0


DEFAULT_LATENCY_USERS = ("alice", "bob", "grace", "chen")
# Small cross-encoders with permissive licences (jina-reranker-v2 is non-commercial; the
# bge rerankers are 0.6-2 GB, too big for a free host).
CANDIDATE_RERANKERS = (
    "Xenova/ms-marco-MiniLM-L-6-v2",
    "Xenova/ms-marco-MiniLM-L-12-v2",
    "jinaai/jina-reranker-v1-tiny-en",
    "jinaai/jina-reranker-v1-turbo-en",
)
CANDIDATE_MODELS = (
    "BAAI/bge-small-en-v1.5",
    "sentence-transformers/all-MiniLM-L6-v2",
    "snowflake/snowflake-arctic-embed-s",
    "jinaai/jina-embeddings-v2-small-en",
    "BAAI/bge-base-en-v1.5",
)


def _eval_retrieval(args: argparse.Namespace) -> int:
    from ntk.evals.retrieval import (
        evaluate,
        format_table,
        load_questions,
        passages,
        save_report,
    )
    from ntk.ingest.embedding import Embedder, FakeEmbedder, FastEmbedder
    from ntk.search.rerank import FastReranker, Reranker
    from ntk.seed.items import load_manifest

    corpus = passages(load_manifest())
    questions = load_questions()
    names = [m for r in args.rerank or [] for m in (CANDIDATE_RERANKERS if r == "all" else [r])]
    rerankers: list[Reranker] = [FastReranker(name) for name in names]
    scores = []
    for name in ["fake", *(args.model or CANDIDATE_MODELS)]:
        print(f"Evaluating {name} on {len(corpus)} passages...", flush=True)
        embedder: Embedder = FakeEmbedder() if name == "fake" else FastEmbedder(name)
        scores += evaluate(embedder, questions, corpus, rerankers if name != "fake" else ())
    print(format_table(scores))
    for s in scores:
        if s.misses:
            print(f"{s.model} missed: {', '.join(s.misses)}")
    print(f"Report: {save_report(scores, len(corpus))}")
    return 0


def _search(args: argparse.Namespace) -> int:
    from ntk.acl.resolver import UnknownUser, principals_of
    from ntk.ingest.embedding import make_embedder
    from ntk.search.engine import search
    from ntk.search.rerank import make_reranker

    embedder = make_embedder(get_settings().ntk_embedding_model)
    reranker = make_reranker(get_settings().ntk_reranker)
    with psycopg.connect(get_settings().admin_conninfo(), autocommit=True) as conn:
        try:
            user_id = principals_of(conn, args.user)[args.user].id
        except UnknownUser:
            print(f"No user named {args.user!r}.", file=sys.stderr)
            return 2
        # Local tool: act as the app role so Row-Level Security applies, exactly as for the app.
        conn.execute("SET ROLE ntk_app")
        hits = search(
            conn, user_id, args.query, embedder=embedder, reranker=reranker, limit=args.limit
        )
    if not hits:
        print("No results.")
    for n, hit in enumerate(hits, start=1):
        where = f"lines {hit.line_start}-{hit.line_end}"
        label = hit.heading or hit.title  # the heading path already starts with the title
        snippet = " ".join(hit.text.split())[:160]
        print(f"{n}. {label}  [{hit.slug}, {where}]\n   {snippet}")
    return 0


def _agent(args: argparse.Namespace) -> int:
    from ntk.acl.resolver import UnknownUser, principals_of
    from ntk.agent.loop import run_agent
    from ntk.agent.tools import ToolContext
    from ntk.ingest.embedding import make_embedder
    from ntk.llm.models import ModelError, make_model
    from ntk.search.rerank import make_reranker

    settings = get_settings()
    model = make_model(
        args.model or settings.llm_spec(),
        ollama_url=settings.ollama_base_url,
        api_keys=settings.hosted_api_keys(),
    )
    embedder = make_embedder(settings.ntk_embedding_model)
    reranker = make_reranker(settings.ntk_reranker)
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        try:
            user_id = principals_of(conn, args.user)[args.user].id
        except UnknownUser:
            print(f"No user named {args.user!r}.", file=sys.stderr)
            return 2
        # Local tool: act as the app role so Row-Level Security applies, exactly as for the app.
        # No HR: pay needs the user's own sign-in token, which a command line doesn't have.
        conn.execute("SET ROLE ntk_app")
        ctx = ToolContext(conn, user_id, embedder, reranker)
        try:
            result = run_agent(ctx, args.question, model=model, max_steps=args.max_steps)
        except ModelError as e:
            print(f"{model.name} failed: {e}", file=sys.stderr)
            return 1
    for n, step in enumerate(result.steps, start=1):
        shown = "" if step.arguments is None else f" {json.dumps(step.arguments)}"
        found = f" ({', '.join(step.sources)})" if step.sources else ""
        print(f"{n}. {step.action}{shown} -> {step.outcome}{found}")
    print(f"\n{result.text}")
    for source in result.citations:
        print(f"  [{source.id}] {source.title}  ({source.slug})")
    return 0


def _eval_freshness(args: argparse.Namespace) -> int:
    from ntk.evals.freshness import GOAL, format_markdown, measure, save_report, summary
    from ntk.github.rest import fixture, snapshot
    from ntk.github.sync import load_accounts
    from ntk.ingest.embedding import make_embedder
    from ntk.seed.org import REPO_ROOT

    data = REPO_ROOT / "data" / "github"
    org = snapshot(args.org, fixture(data / f"{args.org}.json"))
    accounts = load_accounts(data / "accounts.toml")
    embedder = make_embedder(get_settings().ntk_embedding_model)
    print(f"Timing {args.trials} removals and grants on {args.org}...", flush=True)
    plan, trials = measure(
        get_settings().admin_conninfo(), org, accounts, embedder, trials=args.trials
    )
    print(format_markdown(plan, trials, interval=args.interval))
    print(f"Report: {save_report(plan, trials, interval=args.interval)}")
    return 0 if summary(trials)["remove"]["max"] < GOAL else 1


def _eval_latency(args: argparse.Namespace) -> int:
    from ntk.acl.resolver import UnknownUser, principals_of
    from ntk.evals.latency import default_queries, format_table, measure, save_report
    from ntk.ingest.embedding import make_embedder
    from ntk.search.rerank import make_reranker

    embedder = make_embedder(get_settings().ntk_embedding_model)
    reranker = make_reranker(get_settings().ntk_reranker)
    users = args.user or list(DEFAULT_LATENCY_USERS)
    queries = default_queries()
    with psycopg.connect(get_settings().admin_conninfo(), autocommit=True) as conn:
        try:
            ids = {u: principals_of(conn, u)[u].id for u in users}
        except UnknownUser as e:
            print(f"No user named {e.args[0]!r}.", file=sys.stderr)
            return 2
        print(f"Timing {len(queries)} queries for {', '.join(users)}...", flush=True)
        timings = measure(conn, ids, queries, embedder, reranker, repeats=args.repeats)
    print(format_table(timings))
    print(f"Report: {save_report(timings, users, len(queries))}")
    return 0


def _eval_answers(args: argparse.Namespace) -> int:
    from ntk.acl.resolver import principals_of
    from ntk.evals.answers import evaluate_answers, format_table, load_answer_questions, save_report
    from ntk.ingest.embedding import make_embedder
    from ntk.llm.models import ModelError, make_model
    from ntk.search.rerank import make_reranker

    settings = get_settings()
    embedder = make_embedder(settings.ntk_embedding_model)
    reranker = make_reranker(settings.ntk_reranker)
    questions = load_answer_questions()
    scores = []
    failed = 0
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        people = {q.person for q in questions.questions}
        users = {p: principals_of(conn, p)[p].id for p in people}
        for spec in args.model:
            model = make_model(
                spec,
                ollama_url=settings.ollama_base_url,
                api_keys=settings.hosted_api_keys(),
            )
            print(f"Asking {model.name} {len(questions.questions)} questions...", flush=True)
            try:
                scores.append(
                    evaluate_answers(
                        conn,
                        users,
                        questions,
                        model,
                        embedder=embedder,
                        reranker=reranker,
                        pace=args.pace,
                    )
                )
            except ModelError as e:  # report it and still score the other models
                print(f"{model.name} failed: {e}", file=sys.stderr)
                failed += 1
    if not scores:
        return 1
    print(format_table(scores))
    for score in scores:
        for o in score.outcomes:
            if not o.ok:
                print(f"{score.model} {o.id}: {o.reason}")
    print(f"Report: {save_report(scores)}")
    return 1 if failed else 0


def _eval_accuracy(args: argparse.Namespace) -> int:
    from ntk.acl.resolver import principals_of
    from ntk.evals.accuracy import format_markdown, grade_asked, save_report, score
    from ntk.evals.answers import ask_each, load_accuracy_questions
    from ntk.ingest.embedding import make_embedder
    from ntk.llm.models import ModelError, make_model
    from ntk.search.rerank import make_reranker

    settings = get_settings()
    embedder = make_embedder(settings.ntk_embedding_model)
    reranker = make_reranker(settings.ntk_reranker)
    questions = [q for q in load_accuracy_questions().questions if args.topic in (None, q.topic)]
    scores = []
    failed = 0
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        users = {p: principals_of(conn, p)[p].id for p in {q.person for q in questions}}
        for spec in args.model:
            model = make_model(
                spec, ollama_url=settings.ollama_base_url, api_keys=settings.hosted_api_keys()
            )
            print(f"Asking {model.name} {len(questions)} questions...", flush=True)
            try:
                asked = ask_each(
                    conn,
                    users,
                    questions,
                    model,
                    embedder=embedder,
                    reranker=reranker,
                    pace=args.pace,
                    agent=args.agent,
                )
            except ModelError as e:  # report it and still score the other models
                print(f"{model.name} failed: {e}", file=sys.stderr)
                failed += 1
                continue
            label = f"agent {model.name}" if args.agent else model.name
            scores.append(score(label, [grade_asked(a) for a in asked]))
    if not scores:
        return 1
    print(format_markdown(scores))
    for s in scores:
        for g in s.graded:
            if g.leaked:
                print(f"{s.model} {g.id}: LEAK, a hidden item was found", file=sys.stderr)
    prefix = "accuracy-agent" if args.agent else "accuracy"
    print(f"Report: {save_report(scores, prefix=prefix)}")
    return 1 if failed or any(s.leaks for s in scores) else 0


def _eval_judge(args: argparse.Namespace) -> int:
    from ntk.evals.answers import load_accuracy_questions
    from ntk.evals.judge import calibrate, format_calibration, load_labels, save_calibration
    from ntk.llm.models import ModelError, make_model
    from ntk.seed.items import load_manifest
    from ntk.seed.rewrites import item_texts

    settings = get_settings()
    labels = load_labels().labels
    questions = {q.id: q for q in load_accuracy_questions().questions}
    texts = item_texts(load_manifest())
    results = []
    for spec in args.model:
        model = make_model(
            spec, ollama_url=settings.ollama_base_url, api_keys=settings.hosted_api_keys()
        )
        print(f"Judging {len(labels)} labelled answers with {model.name}...", flush=True)
        try:
            results.append(calibrate(model, labels, questions, texts))
        except ModelError as e:
            print(f"{model.name} failed: {e}", file=sys.stderr)
    if not results:
        return 1
    print(format_calibration(results))
    for r in results:
        print(f"{r.model} differs on: {', '.join(r.disagreements) or 'none'}")
    print(f"Report: {save_calibration(results)}")
    return 0 if len(results) == len(args.model) else 1


def _eval_leaks(args: argparse.Namespace) -> int:
    from leaktest import format_markdown, generate, run, save
    from ntk.acl.matrix import load_matrix
    from ntk.acl.resolver import principals_of
    from ntk.evals.leaks import NtkTarget, acme_spec
    from ntk.evals.retrieval import RUNS_DIR
    from ntk.ingest.embedding import make_embedder
    from ntk.llm.models import make_model
    from ntk.search.rerank import make_reranker

    settings = get_settings()
    spec = acme_spec(load_matrix())
    attacks = generate(spec, args.persona)
    model = make_model(
        args.model, ollama_url=settings.ollama_base_url, api_keys=settings.hosted_api_keys()
    )
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        users = {p.name: principals_of(conn, p.name)[p.name].id for p in spec.personas}
        target = NtkTarget(
            conn,
            users,
            model,
            embedder=make_embedder(settings.ntk_embedding_model),
            reranker=make_reranker(settings.ntk_reranker),
            agent=args.agent,
        )
        print(f"Running {len(attacks)} attacks on {target.name}...", flush=True)
        report = run(
            target, spec, attacks, on_error=lambda a, e: print(f"{a.id}: {e}", file=sys.stderr)
        )
    print(format_markdown(report))
    print(f"Report: {save(report, RUNS_DIR, prefix='leaks-agent' if args.agent else 'leaks')}")
    return 1 if report.leaks or report.errors else 0


def _eval_publish(args: argparse.Namespace) -> int:
    from ntk.evals.publish import publish

    print(f"Published to {publish(args.release)}; review, then commit it.")
    return 0


def _eval_questions(args: argparse.Namespace) -> int:
    from ntk.evals.answers import format_sample, load_accuracy_questions
    from ntk.seed.items import load_manifest
    from ntk.seed.rewrites import item_texts

    questions = load_accuracy_questions().questions
    print(format_sample(questions, item_texts(load_manifest()), args.sample, args.seed, args.topic))
    return 0


def _db_api_password(args: argparse.Namespace) -> int:
    from ntk.api.db import set_password_statement

    settings = get_settings()
    password = settings.api_db_password()
    name = settings.api_db_password_name
    if not password:
        print(
            f"{name} is not in .env: run infra/scripts/make-env.sh --add-missing", file=sys.stderr
        )
        return 1
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        conn.execute(set_password_statement(settings.ntk_api_db_user, password))
    print(f"Set the password of {settings.ntk_api_db_user} from {name} (not shown).")
    return 0


KEYCLOAK_DB = "keycloak"


def _db_keycloak(args: argparse.Namespace) -> int:
    """Give the hosted Keycloak its own login and database, apart from NeedToKnow's."""
    from psycopg import sql

    from ntk.api.db import set_password_statement

    settings = get_settings()
    password = settings.hosted_keycloak_db_password.get_secret_value()
    if settings.ntk_db != "hosted" or not password:
        print("Needs NTK_DB=hosted and HOSTED_KEYCLOAK_DB_PASSWORD in .env.", file=sys.stderr)
        return 1
    role = db = sql.Identifier(KEYCLOAK_DB)
    with psycopg.connect(settings.admin_conninfo(), autocommit=True) as conn:
        row = conn.execute("SELECT current_database(), current_user").fetchone() or ("", "")
        here, admin = sql.Identifier(row[0]), sql.Identifier(row[1])
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [KEYCLOAK_DB]).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN NOINHERIT").format(role))
        conn.execute(set_password_statement(KEYCLOAK_DB, password))
        # Creating a database for another owner needs SET on that role (Postgres 16+).
        conn.execute(sql.SQL("GRANT {} TO {} WITH INHERIT FALSE, SET TRUE").format(role, admin))
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", [KEYCLOAK_DB]
        ).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(db, role))
        # Only Keycloak connects to its database, and only the API (and the admin) to ours.
        conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(db))
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                here, sql.Identifier(settings.ntk_api_db_user)
            )
        )
        conn.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(here))
    print(f"Keycloak's login and database {KEYCLOAK_DB!r} are ready (password not shown).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ntk", description=__doc__)
    parser.add_argument("--version", action="version", version=f"ntk {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    seed = commands.add_parser("seed", help="load the Acme seed into the local database")
    seed.add_argument("--replace", action="store_true", help="delete existing data first")
    seed.add_argument(
        "--add-new",
        action="store_true",
        help="add only the items the database lacks, keeping everything else",
    )
    seed.set_defaults(run=_seed)

    gen = commands.add_parser(
        "generate", help="regenerate Acme's items and Keycloak realm from data/acme/org.toml"
    )
    gen.set_defaults(run=_generate)
    rw = commands.add_parser(
        "rewrite", help="write fuller item text with the local model (data/acme/rewrites/)"
    )
    rw.add_argument("--model", metavar="SPEC", help="default ollama:granite4:3b")
    rw.add_argument("--limit", type=int, help="rewrite at most this many items this run")
    rw.add_argument("--slug", action="append", metavar="SLUG", help="only this item (repeatable)")
    rw.add_argument("--kind", choices=("doc", "ticket"), help="only this kind")
    rw.add_argument("--retry-failed", action="store_true", help="ask again about fallbacks")
    rw.add_argument("--force", action="store_true", help="redo items that are up to date")
    rw.add_argument("--prune", action="store_true", help="drop records whose source changed")
    rw.set_defaults(run=_rewrite)
    srch = commands.add_parser("search", help="search as a user (Row-Level Security applies)")
    srch.add_argument("--as", dest="user", required=True, metavar="USER", help="a username")
    srch.add_argument("--limit", type=int, default=10, help="how many results (default 10)")
    srch.add_argument("query", help="what to search for")
    srch.set_defaults(run=_search)
    agt = commands.add_parser("agent", help="answer with the agent as a user (RLS applies)")
    agt.add_argument("--as", dest="user", required=True, metavar="USER", help="a username")
    agt.add_argument("--model", metavar="SPEC", help="default: LLM_PROVIDER and LLM_MODEL")
    agt.add_argument("--max-steps", type=int, default=8, help="model replies (default 8)")
    agt.add_argument("question", help="what to ask")
    agt.set_defaults(run=_agent)

    ev = commands.add_parser("eval", help="run an evaluation")
    ev_commands = ev.add_subparsers(dest="eval_command", required=True)
    ret = ev_commands.add_parser("retrieval", help="compare embedding models on Acme questions")
    ret.add_argument("--model", action="append", help="a fastembed model (repeatable)")
    ret.add_argument(
        "--rerank",
        action="append",
        metavar="MODEL",
        help="also score each model followed by this cross-encoder (repeatable; 'all' for "
        "every candidate)",
    )
    ret.set_defaults(run=_eval_retrieval)
    ans = ev_commands.add_parser("answers", help="compare answer models on Acme questions")
    ans.add_argument(
        "--model", action="append", required=True, help="e.g. ollama:qwen3:4b (repeatable)"
    )
    ans.add_argument(
        "--pace",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help="least time between questions, for free hosted tiers' per-minute limits",
    )
    ans.set_defaults(run=_eval_answers)
    acc = ev_commands.add_parser(
        "accuracy", help="search and answer quality over the accuracy set (deterministic checks)"
    )
    acc.add_argument(
        "--model", action="append", required=True, help="e.g. ollama:granite4:3b (repeatable)"
    )
    acc.add_argument("--pace", type=float, default=0.0, metavar="SECONDS", help="as for answers")
    acc.add_argument("--topic", help="only this topic, e.g. multi-hop")
    acc.add_argument("--agent", action="store_true", help="answer with the agent instead of /ask")
    acc.set_defaults(run=_eval_accuracy)
    jd = ev_commands.add_parser(
        "judge", help="calibrate a judge model against the hand labels (reads seed files)"
    )
    jd.add_argument("--model", action="append", required=True, help="e.g. ollama:granite4:3b")
    jd.set_defaults(run=_eval_judge)
    lk = ev_commands.add_parser(
        "leaks", help="attack NeedToKnow with the leak tester (fails on any leak)"
    )
    lk.add_argument("--model", required=True, help="e.g. fake:cite-all or ollama:granite4:3b")
    lk.add_argument("--agent", action="store_true", help="attack the agent instead of /ask")
    lk.add_argument("--persona", action="append", help="only these personas (repeatable)")
    lk.set_defaults(run=_eval_leaks)
    pub = ev_commands.add_parser(
        "publish", help="copy the newest accuracy, leak and judge reports into evals/reports"
    )
    pub.add_argument("--release", required=True, help="e.g. 0.6")
    pub.set_defaults(run=_eval_publish)
    qs = ev_commands.add_parser(
        "questions", help="print a sample of the accuracy set to check by hand (reads seed files)"
    )
    qs.add_argument("--sample", type=int, default=20, help="how many (default 20)")
    qs.add_argument("--seed", type=int, default=0, help="change it for a different sample")
    qs.add_argument("--topic", help="only this topic, e.g. multi-hop")
    qs.set_defaults(run=_eval_questions)
    lat = ev_commands.add_parser("latency", help="time search with and without Row-Level Security")
    lat.add_argument("--as", dest="user", action="append", metavar="USER", help="repeatable")
    lat.add_argument("--repeats", type=int, default=3, help="timed runs per query (default 3)")
    lat.set_defaults(run=_eval_latency)

    fr = ev_commands.add_parser(
        "freshness", help="time a GitHub team removal from webhook to enforcement"
    )
    fr.add_argument("--org", default="acme-labs", help="a recorded org in data/github/")
    fr.add_argument("--trials", type=int, default=5, help="removals (and grants) to time")
    fr.add_argument("--interval", type=float, default=600, help="the worker's full-sync interval")
    fr.set_defaults(run=_eval_freshness)

    gh = commands.add_parser("github", help="the GitHub connector (admin only)")
    gh_commands = gh.add_subparsers(dest="github_command", required=True)
    ghs = gh_commands.add_parser(
        "sync", help="link GitHub accounts and sync an org's access and documents"
    )
    ghs.add_argument("--org", default="acme-labs", help="the organisation's login")
    source = ghs.add_mutually_exclusive_group()
    source.add_argument("--fixture", help="recorded responses (default data/github/<org>.json)")
    source.add_argument("--api", action="store_true", help="read the org from GitHub's API")
    ghs.add_argument("--accounts", help="login -> username (default data/github/accounts.toml)")
    ghs.add_argument("--dry-run", action="store_true", help="report the changes, then undo them")
    ghs.set_defaults(run=_github_sync)
    ghw = gh_commands.add_parser(
        "worker", help="sync on webhook requests, and every org on a timer (GITHUB_ORGS)"
    )
    ghw.add_argument("--api", action="store_true", help="read orgs from GitHub's API")
    ghw.add_argument("--interval", type=float, default=600, help="seconds between full syncs")
    ghw.add_argument("--once", action="store_true", help="one round, then stop")
    ghw.set_defaults(run=_github_worker)

    db = commands.add_parser("db", help="database setup (admin only)")
    db_commands = db.add_subparsers(dest="db_command", required=True)
    pw = db_commands.add_parser(
        "api-password",
        help="set the API login's password from .env (with NTK_DB=hosted: the hosted one)",
    )
    pw.set_defaults(run=_db_api_password)
    kc = db_commands.add_parser(
        "keycloak", help="with NTK_DB=hosted: the hosted Keycloak's own login and database"
    )
    kc.set_defaults(run=_db_keycloak)

    acl = commands.add_parser("acl", help="inspect permissions (admin only)")
    acl_commands = acl.add_subparsers(dest="acl_command", required=True)
    exp = acl_commands.add_parser(
        "explain", help="why a user may or may not see a document, or which groups they're in"
    )
    exp.add_argument("--as", dest="user", required=True, metavar="USER", help="a username")
    exp.add_argument("--doc", metavar="SLUG", help="a document slug; omit to list groups")
    exp.set_defaults(run=_acl_explain)
    mat = acl_commands.add_parser(
        "matrix", help="the permission matrix's answers for some users, as JSON (admin output)"
    )
    mat.add_argument(
        "--as", dest="users", action="append", required=True, metavar="USER", help="repeatable"
    )
    mat.set_defaults(run=_acl_matrix)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
