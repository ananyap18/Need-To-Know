"""Policies compute the user's principals once per query, not once per row.

Revision ID: 0006
Revises: 0005

Called directly in a policy, `ntk_current_principals()` (a recursive walk of nested groups)
could run once for every row the planner checks: a keyword search under Row-Level Security
took 115 ms instead of 1 ms. Wrapped in a scalar subquery it becomes an InitPlan that runs
once per query. Who sees what is unchanged.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DROP POLICY document_access_own ON document_access;
        CREATE POLICY document_access_own ON document_access FOR SELECT
            USING (principal_id = ANY ((SELECT ntk_current_principals())::uuid[]));
        DROP POLICY document_visible ON document;
        CREATE POLICY document_visible ON document FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = document.id
                  AND a.principal_id = ANY ((SELECT ntk_current_principals())::uuid[])
            ));
        DROP POLICY chunk_visible ON chunk;
        CREATE POLICY chunk_visible ON chunk FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = chunk.document_id
                  AND a.principal_id = ANY ((SELECT ntk_current_principals())::uuid[])
            ));
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY document_access_own ON document_access;
        CREATE POLICY document_access_own ON document_access FOR SELECT
            USING (principal_id = ANY (ntk_current_principals()));
        DROP POLICY document_visible ON document;
        CREATE POLICY document_visible ON document FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = document.id
                  AND a.principal_id = ANY (ntk_current_principals())
            ));
        DROP POLICY chunk_visible ON chunk;
        CREATE POLICY chunk_visible ON chunk FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = chunk.document_id
                  AND a.principal_id = ANY (ntk_current_principals())
            ));
        """
    )
