"""Grounded starter suggestions (ADR 0009 §5): ``suggestion``, one row per suggestion
kept; ``agent_run.cr_id`` nullable with ``agent_run.project_id`` beside it, so a run
with no CR (the Suggester's) is metered like any other; ``cr.from_suggestion_id``.

The downgrade deletes the runs that have no CR: the old schema can't hold them.

Revision ID: 0008
Revises: 0007
Created: 2026-11-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column('agent_run', 'cr_id', existing_type=sa.Text(), nullable=True)
    op.add_column('agent_run', sa.Column('project_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_agent_run_project_id_project'), 'agent_run', 'project', ['project_id'], ['id'], ondelete='CASCADE')
    op.create_table('suggestion',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('change_type', sa.Text(), nullable=False),
    sa.Column('why', sa.Text(), nullable=False),
    sa.Column('cites', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('agent_run_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('dismissed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("change_type IN ('config_value', 'logic_change', 'new_capability')", name=op.f('ck_suggestion_change_type')),
    sa.ForeignKeyConstraint(['agent_run_id'], ['agent_run.id'], name=op.f('fk_suggestion_agent_run_id_agent_run'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_suggestion_org_id_org'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_suggestion_project_id_project'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_suggestion'))
    )
    op.create_index(op.f('ix_suggestion_project_id'), 'suggestion', ['project_id'], unique=False)
    op.add_column('cr', sa.Column('from_suggestion_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_cr_from_suggestion_id_suggestion'), 'cr', 'suggestion', ['from_suggestion_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint(op.f('fk_cr_from_suggestion_id_suggestion'), 'cr', type_='foreignkey')
    op.drop_column('cr', 'from_suggestion_id')
    op.drop_index(op.f('ix_suggestion_project_id'), table_name='suggestion')
    op.drop_table('suggestion')
    op.execute('DELETE FROM agent_run WHERE cr_id IS NULL')
    op.drop_constraint(op.f('fk_agent_run_project_id_project'), 'agent_run', type_='foreignkey')
    op.drop_column('agent_run', 'project_id')
    op.alter_column('agent_run', 'cr_id', existing_type=sa.Text(), nullable=False)
