"""`ntk_user_id(username)`: the API turns a signed-in username into the identity to set.

Revision ID: 0010
Revises: 0009

The app role can't read the identity tables, so this SECURITY DEFINER function looks up one
user by name and returns only their id (NULL for unknown names or groups). It reveals nothing
about groups or documents; the API calls it only with the username from a verified token.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION ntk_user_id(username text) RETURNS uuid
            LANGUAGE sql STABLE SECURITY DEFINER
            SET search_path = pg_catalog, public
        AS $fn$
            SELECT p.id FROM principal p WHERE p.kind = 'user' AND p.name = username
        $fn$;
        REVOKE ALL ON FUNCTION ntk_user_id(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION ntk_user_id(text) TO ntk_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION ntk_user_id(text)")
