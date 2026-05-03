"""Add pgvector support

Revision ID: 1b489abdb0b0
Revises: 431d6d3f5a63
Create Date: 2026-05-02 12:11:56.222476

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "1b489abdb0b0"
down_revision: Union[str, None] = "431d6d3f5a63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# alembic/versions/xxx_add_pgvector_support.py

"""Add pgvector support

Revision ID: 1b489abdb0b0
"""


def upgrade() -> None:
    # Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Create document_embeddings table
    op.execute("""
        CREATE TABLE IF NOT EXISTS document_embeddings (
            id VARCHAR(64) PRIMARY KEY,
            collection_name VARCHAR(255) NOT NULL,
            document TEXT NOT NULL,
            embedding vector(384) NOT NULL,
            metadata TEXT[] DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create indexes
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_collection_name 
        ON document_embeddings(collection_name)
    """)

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_embedding_cosine 
        ON document_embeddings 
        USING ivfflat (embedding vector_cosine_ops)
        WITH (lists = 100)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS document_embeddings")
    op.execute("DROP EXTENSION IF EXISTS vector")
