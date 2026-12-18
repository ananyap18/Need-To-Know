"""Take away temporary objects from everyone but the admin: the app never needs them.

Revision ID: 0003
Revises: 0002

Defence in depth. RLS already runs before non-leakproof functions in a query, so a function that
prints every row it is given only sees allowed rows (tested); without TEMP the app role can't
even create such a function.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
        END
        $$;
        """
    )
