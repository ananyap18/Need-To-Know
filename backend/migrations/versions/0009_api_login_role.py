"""The API's own database login, `ntk_api`: it can only ever act as `ntk_app`.

Revision ID: 0009
Revises: 0008

- LOGIN, but NOINHERIT and no grants of its own: by itself it can read nothing.
- A member of `ntk_app`, and every session starts as `ntk_app` (`SET role` at login), so
  Row-Level Security always applies and search's app-role guard passes. If anything ran
  `RESET ROLE`, the session would fall back to a role that can't read any table.
- No password here (migrations are committed): `ntk db api-password` sets it from .env.
Roles are cluster-wide: created only if missing; the downgrade leaves it in place.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ntk_api') THEN
                CREATE ROLE ntk_api LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB
                    NOCREATEROLE NOREPLICATION;
            END IF;
        END
        $$;
        GRANT ntk_app TO ntk_api;
        ALTER ROLE ntk_api SET role = 'ntk_app';
        """
    )


def downgrade() -> None:
    op.execute("ALTER ROLE ntk_api RESET role; REVOKE ntk_app FROM ntk_api;")
