"""The explore stage (ADR 0007 §4): ``exploration``, one row per run, with each code
repo's state, the impact snapshot (no source text) and LOGIQ's notes.

Revision ID: 0006
Revises: 0005
Created: 2026-11-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('exploration',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('cr_id', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('outcome', sa.Text(), nullable=True),
    sa.Column('error_kind', sa.Text(), nullable=True),
    sa.Column('systems', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('impact', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('agent_run_id', sa.Uuid(), nullable=True),
    sa.Column('notes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.CheckConstraint("outcome IS NULL OR outcome IN ('ok', 'error')", name=op.f('ck_exploration_outcome')),
    sa.ForeignKeyConstraint(['agent_run_id'], ['agent_run.id'], name=op.f('fk_exploration_agent_run_id_agent_run'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['cr_id'], ['cr.id'], name=op.f('fk_exploration_cr_id_cr'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_exploration_org_id_org'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exploration'))
    )
    op.create_index('ix_exploration_cr_id_id', 'exploration', ['cr_id', 'id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_exploration_cr_id_id', table_name='exploration')
    op.drop_table('exploration')
