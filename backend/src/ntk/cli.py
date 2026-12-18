"""The `ntk` command line tool."""

import argparse
import sys

import psycopg

from ntk import __version__
from ntk.config import get_settings


def _seed(args: argparse.Namespace) -> int:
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
    with psycopg.connect(get_settings().admin_conninfo()) as conn, conn.transaction():
        if not is_empty(conn):
            if not args.replace:
                print("The database already has data; pass --replace to reload the seed.")
                return 1
            clear(conn)
        write_items(conn, manifest, write_org(conn, org))
        chunks = chunk_documents(conn)
    print(
        f"Seeded {len(org.people)} people, {len(org.group)} groups, "
        f"{len(manifest.items)} items and {chunks} chunks."
    )
    return 0


def _generate(args: argparse.Namespace) -> int:
    from ntk.seed.generate import generate, write
    from ntk.seed.org import load_org
    from ntk.seed.realm import REALM_FILE, write_realm

    org = load_org()
    specs = generate(org)
    write(specs)
    write_realm(org)
    print(f"Wrote {len(specs)} items to data/acme/ and the realm to {REALM_FILE.name}.")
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ntk", description=__doc__)
    parser.add_argument("--version", action="version", version=f"ntk {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    seed = commands.add_parser("seed", help="load the Acme seed into the local database")
    seed.add_argument("--replace", action="store_true", help="delete existing data first")
    seed.set_defaults(run=_seed)

    gen = commands.add_parser(
        "generate", help="regenerate Acme's items and Keycloak realm from data/acme/org.toml"
    )
    gen.set_defaults(run=_generate)
    acl = commands.add_parser("acl", help="inspect permissions (admin only)")
    acl_commands = acl.add_subparsers(dest="acl_command", required=True)
    exp = acl_commands.add_parser(
        "explain", help="why a user may or may not see a document, or which groups they're in"
    )
    exp.add_argument("--as", dest="user", required=True, metavar="USER", help="a username")
    exp.add_argument("--doc", metavar="SLUG", help="a document slug; omit to list groups")
    exp.set_defaults(run=_acl_explain)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
