"""Chunk embeddings for vector search: a 512-dimension column and an HNSW index (cosine).

Revision ID: 0007
Revises: 0006

512 is the dimension of jina-embeddings-v2-small-en, chosen by the retrieval test (D-025).
Filled when chunks are written; existing chunks stay empty until the next `ntk seed`, and
search skips chunks without an embedding. Row-Level Security on `chunk` is unchanged: the
index only orders candidates, and every row still passes the policy before it's returned.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE EXTENSION IF NOT EXISTS vector;
        ALTER TABLE chunk ADD COLUMN embedding vector(512);
        CREATE INDEX chunk_embedding_idx ON chunk USING hnsw (embedding vector_cosine_ops);
        """
    )


def downgrade() -> None:
    # The extension stays: other databases in the cluster, or other columns, may use it.
    op.execute("ALTER TABLE chunk DROP COLUMN embedding")
