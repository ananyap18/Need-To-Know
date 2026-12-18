"""Audit who really asked when someone views the demo as another persona.

Revision ID: 0012
Revises: 0011

`user_id` stays the identity the question ran as (what RLS checked). `acted_by` is the
signed-in username from the token when that differs, and NULL for ordinary questions. The app
role already has INSERT on the table, so no grant changes.
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE audit_event ADD COLUMN acted_by text")


def downgrade() -> None:
    op.execute("ALTER TABLE audit_event DROP COLUMN acted_by")
