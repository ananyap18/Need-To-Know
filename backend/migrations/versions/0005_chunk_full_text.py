"""Full-text search on chunks: title (weight A), heading (B) and body, with a GIN index.

Revision ID: 0005
Revises: 0004

Filled when chunks are written (the title lives on the document, so it can't be a generated
column). Existing chunks get it here.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE chunk ADD COLUMN search_vector tsvector;
        UPDATE chunk c SET search_vector =
            setweight(to_tsvector('english', d.title), 'A')
            || setweight(to_tsvector('english', coalesce(c.heading, '')), 'B')
            || to_tsvector('english', c.body)
        FROM document d WHERE d.id = c.document_id;
        ALTER TABLE chunk ALTER COLUMN search_vector SET NOT NULL;
        CREATE INDEX chunk_search_idx ON chunk USING gin (search_vector);
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE chunk DROP COLUMN search_vector")
