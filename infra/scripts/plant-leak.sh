#!/usr/bin/env bash
# Self-test of the leak gate: plant a real leak and check the leak suite catches it.
#
# Adds a migration that opens the Row-Level Security policies on documents and chunks to
# everyone (USING (true)), runs the outsider leak test against a database migrated with it, and
# succeeds only if that test FAILS. The planted migration is removed however this script ends.
# Runs from anywhere; needs the test database settings the backend tests use (as in CI).
set -euo pipefail

backend="$(cd "$(dirname "$0")/../../backend" && pwd)"
cd "$backend"
head="$(uv run --locked alembic heads | awk '{print $1}')"
planted="migrations/versions/9999_planted_leak.py"
trap 'rm -f "$planted"' EXIT

cat > "$planted" <<EOF
"""PLANTED LEAK for the leak gate's self-test: never commit this file.

Revision ID: 9999
Revises: ${head}
"""

from alembic import op

revision = "9999"
down_revision = "${head}"


def upgrade() -> None:
    op.execute("ALTER POLICY document_visible ON document USING (true)")
    op.execute("ALTER POLICY chunk_visible ON chunk USING (true)")


def downgrade() -> None:
    raise NotImplementedError
EOF

echo "Planted: RLS opened after migration ${head}. The leak test must now fail."
if uv run --locked pytest -q -p no:cacheprovider \
    "tests/evals/test_leaks.py::test_nothing_leaks_to_outsiders_through_ask_or_the_agent"; then
  echo "FAIL: the leak suite passed with a planted leak" >&2
  exit 1
fi
echo "OK: the leak suite caught the planted leak."
