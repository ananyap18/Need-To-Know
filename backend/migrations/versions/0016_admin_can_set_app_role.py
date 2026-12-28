"""Let a non-superuser admin switch to the app role, as on Neon.

Revision ID: 0016
Revises: 0015

The CLI, the evals and the leak tester connect as the admin and run `SET ROLE ntk_app`, so
Row-Level Security applies as it does for the API. A superuser may always do that. On Neon the
admin (`neondb_owner`) is not one, and since Postgres 16 creating a role grants its creator
only ADMIN on it, not SET. This grants SET without INHERIT: the admin can become `ntk_app`
but gains none of its privileges by being a member. Nothing changes for a superuser.
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
                EXECUTE format('GRANT ntk_app TO %I WITH INHERIT FALSE, SET TRUE',
                               current_user);
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
                EXECUTE format('REVOKE ntk_app FROM %I', current_user);
            END IF;
        END
        $$;
        """
    )
