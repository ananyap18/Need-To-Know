"""Audit log: who asked what, which chunks the model saw, and which it cited.

Revision ID: 0008
Revises: 0007

Append-only for the app: `ntk_app` may only INSERT, and only events for the user it's acting
as (the policy checks `user_id` against the identity). It can't read the log (other people's
questions), change it or delete from it. Admins read it directly.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE audit_event (
            id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            at              timestamptz NOT NULL DEFAULT now(),
            user_id         uuid NOT NULL REFERENCES app_user (principal_id),
            action          text NOT NULL CHECK (action IN ('answer')),
            question        text NOT NULL,
            model           text NOT NULL,
            shown_chunk_ids uuid[] NOT NULL,
            cited_chunk_ids uuid[] NOT NULL,
            found           boolean NOT NULL
        );
        CREATE INDEX audit_event_user_at_idx ON audit_event (user_id, at);
        ALTER TABLE audit_event ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_event FORCE ROW LEVEL SECURITY;
        CREATE POLICY audit_event_own_insert ON audit_event FOR INSERT
            WITH CHECK (user_id = ANY ((SELECT ntk_current_principals())::uuid[]));
        GRANT INSERT ON audit_event TO ntk_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE audit_event")
