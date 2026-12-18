"""The `ntk` command line tool."""

import argparse
import sys

import psycopg

from ntk import __version__
from ntk.config import get_settings


def _seed(args: argparse.Namespace) -> int:
    from ntk.seed.load import clear, is_empty, write_org
    from ntk.seed.org import load_org

    org = load_org()
    with psycopg.connect(get_settings().admin_conninfo()) as conn, conn.transaction():
        if not is_empty(conn):
            if not args.replace:
                print("The database already has data; pass --replace to reload the seed.")
                return 1
            clear(conn)
        write_org(conn, org)
    print(f"Seeded {len(org.people)} people and {len(org.group)} groups.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ntk", description=__doc__)
    parser.add_argument("--version", action="version", version=f"ntk {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    seed = commands.add_parser("seed", help="load the Acme seed into the local database")
    seed.add_argument("--replace", action="store_true", help="delete existing data first")
    seed.set_defaults(run=_seed)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.run(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
