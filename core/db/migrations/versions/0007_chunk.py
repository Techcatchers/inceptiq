"""Embedded text (PRD 05 §2, ADR 0006 §6): pgvector's extension and ``chunk``, one row
per embedded planning line item, gone with its node or its project. Only the columns
the line items need; a document's columns arrive with the documents.

No ANN index: HNSW and IVFFlat stop at 2,000 dimensions, and the vectors are 3,072;
an exact scan over a project's line items is instant. Note: ``halfvec(3072)`` or
a Matryoshka cut to 1,536 if an index is ever needed.

The extension goes in ``public``, database-wide, and the downgrade leaves it: another
schema (a test's, say) may use it. Its type is named ``public.vector`` here and in the
app, so no search path needs ``public`` on it.

Revision ID: 0007
Revises: 0006
Created: 2026-11-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS vector SCHEMA public')
    op.create_table('chunk',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('node_id', sa.BigInteger(), nullable=True),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('text_hash', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['node_id'], ['node.id'], name=op.f('fk_chunk_node_id_node'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_chunk_project_id_project'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chunk')),
    sa.UniqueConstraint('node_id', name=op.f('uq_chunk_node_id'))
    )
    op.execute('ALTER TABLE chunk ADD COLUMN embedding public.vector(3072) NOT NULL')


def downgrade() -> None:
    op.drop_table('chunk')
