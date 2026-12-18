"""Chunks: searchable slices of documents, under the same Row-Level Security as documents.

Revision ID: 0004
Revises: 0003

A chunk is visible exactly when its document is. Whether to copy the access list onto each chunk
for speed is decided by measurement in the query-plan task, not assumed here.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE chunk (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            document_id uuid NOT NULL REFERENCES document (id) ON DELETE CASCADE,
            ordinal     integer NOT NULL CHECK (ordinal >= 0),
            heading     text,
            body        text NOT NULL CHECK (body <> ''),
            -- Where the chunk sits in its document: body = document.body[char_start:char_end].
            char_start  integer NOT NULL CHECK (char_start >= 0),
            char_end    integer NOT NULL CHECK (char_end > char_start),
            line_start  integer NOT NULL CHECK (line_start >= 1),
            line_end    integer NOT NULL CHECK (line_end >= line_start),
            UNIQUE (document_id, ordinal)
        );

        ALTER TABLE chunk ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chunk FORCE ROW LEVEL SECURITY;
        CREATE POLICY chunk_visible ON chunk FOR SELECT
            USING (EXISTS (
                SELECT 1 FROM document_access a
                WHERE a.document_id = chunk.document_id
                  AND a.principal_id = ANY (ntk_current_principals())
            ));
        GRANT SELECT ON chunk TO ntk_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE chunk")
