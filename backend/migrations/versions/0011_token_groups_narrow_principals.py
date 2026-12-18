"""A request may narrow a user's groups to the ones their fresh token still lists.

Revision ID: 0011
Revises: 0010

Group membership lives in two places: the identity tables here and Keycloak. When someone is
removed from a Keycloak group, their next access token (fetched on every question) no longer
lists it. The API passes that list as the transaction-local setting `ntk.groups` (a JSON array
of group names), and `ntk_current_principals()` then keeps a group only if BOTH sources say the
user is in it. The user's own principal always stays. With no setting (the CLI, tests, seeding)
nothing changes; a setting that is not a JSON array makes the query fail, never widen.
Narrowing can only remove principals, so it can never show a document that RLS alone hides.
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

NARROWED = """
CREATE OR REPLACE FUNCTION ntk_current_principals() RETURNS uuid[]
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
AS $fn$
    WITH RECURSIVE reach (id) AS (
        SELECT p.id
        FROM principal p
        WHERE p.kind = 'user'
          AND p.id = NULLIF(current_setting('ntk.user_id', true), '')::uuid
        UNION
        SELECT gm.group_id
        FROM group_member gm
        JOIN reach r ON gm.member_id = r.id
    ),
    narrowing AS (
        SELECT NULLIF(current_setting('ntk.groups', true), '')::jsonb AS names
    )
    SELECT coalesce(array_agg(r.id), '{}')
    FROM reach r
    JOIN principal p ON p.id = r.id
    CROSS JOIN narrowing n
    WHERE p.kind = 'user'
       OR n.names IS NULL
       OR p.name IN (SELECT jsonb_array_elements_text(n.names))
$fn$
"""

ORIGINAL = """
CREATE OR REPLACE FUNCTION ntk_current_principals() RETURNS uuid[]
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = pg_catalog, public
AS $fn$
    WITH RECURSIVE reach (id) AS (
        SELECT p.id
        FROM principal p
        WHERE p.kind = 'user'
          AND p.id = NULLIF(current_setting('ntk.user_id', true), '')::uuid
        UNION
        SELECT gm.group_id
        FROM group_member gm
        JOIN reach r ON gm.member_id = r.id
    )
    SELECT coalesce(array_agg(id), '{}') FROM reach
$fn$
"""


def upgrade() -> None:
    op.execute(NARROWED)


def downgrade() -> None:
    op.execute(ORIGINAL)
