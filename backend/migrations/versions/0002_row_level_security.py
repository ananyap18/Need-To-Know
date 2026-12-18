"""Row-Level Security on document content, an app role that can't bypass it.

Revision ID: 0002
Revises: 0001

The app connects as (a login role in) `ntk_app` and sets the user's identity per transaction:
    SELECT set_config('ntk.user_id', '<user uuid>', true)   -- like SET LOCAL, but parameterized
Without an identity, every policy below matches nothing.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        -- Roles are cluster-wide, so another database (e.g. the test one) may have made it.
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ntk_app') THEN
                CREATE ROLE ntk_app NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
            END IF;
        END
        $$;

        -- The current user's principals: the user, plus every group that contains them,
        -- directly or through nested groups. UNION (not UNION ALL) stops on group cycles.
        -- Only a user can be the starting point; no identity gives an empty array.
        -- SECURITY DEFINER: reads the membership tables, which ntk_app itself cannot.
        CREATE FUNCTION ntk_current_principals() RETURNS uuid[]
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
        $fn$;
        REVOKE ALL ON FUNCTION ntk_current_principals() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION ntk_current_principals() TO ntk_app;

        -- Access entries: only those granting one of your own principals. So you can't
        -- even list the ids of documents you may not see.
        ALTER TABLE document_access ENABLE ROW LEVEL SECURITY;
        ALTER TABLE document_access FORCE ROW LEVEL SECURITY;
        CREATE POLICY document_access_own ON document_access FOR SELECT
            USING (principal_id = ANY (ntk_current_principals()));

        -- Documents: those with an access entry for one of your principals.
        ALTER TABLE document ENABLE ROW LEVEL SECURITY;
        ALTER TABLE document FORCE ROW LEVEL SECURITY;
        CREATE POLICY document_visible ON document FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = document.id
                  AND a.principal_id = ANY (ntk_current_principals())
            ));

        -- Read-only, and only the tables above. No identity tables, no writes.
        GRANT SELECT ON document, document_access TO ntk_app;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        REVOKE ALL ON document, document_access FROM ntk_app;
        DROP POLICY document_visible ON document;
        ALTER TABLE document NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE document DISABLE ROW LEVEL SECURITY;
        DROP POLICY document_access_own ON document_access;
        ALTER TABLE document_access NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE document_access DISABLE ROW LEVEL SECURITY;
        DROP FUNCTION ntk_current_principals();
        -- The ntk_app role stays: roles are cluster-wide and other databases may use it.
        """
    )
