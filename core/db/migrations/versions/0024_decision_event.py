"""Retiring a decision (ADR 0017 §5, §7): the insert-only ``decision_event`` audit,
one row per admin retire or supersede, with its actor and reason. ``decision.status``
has no check constraint, so the new ``retired`` status needs no DDL.

**The downgrade is lossy.** It sets every ``retired`` decision back to ``confirmed``
(or to ``superseded`` when an admin superseded it, keeping its ``superseded_by``
pointer) and drops ``decision_event``: retired decisions become reusable again by new
questions, and who retired them, when and why are lost.

Revision ID: 0024
Revises: 0021
Created: 2026-11-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0024'
down_revision: str | None = '0021'  # 0022 (ADR 0015) and 0023 (ADR 0016) renumber
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'decision_event',
        sa.Column('id', sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('decision_id', sa.Text(), nullable=False),
        sa.Column('type', sa.Text(), nullable=False),
        sa.Column('actor', sa.Uuid(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column(
            'data',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            'at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("type IN ('retired')", name=op.f('ck_decision_event_type')),
        sa.ForeignKeyConstraint(
            ['org_id'], ['org.id'], name=op.f('fk_decision_event_org_id_org'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['decision_id'], ['decision.id'], name=op.f('fk_decision_event_decision_id_decision')
        ),
        sa.ForeignKeyConstraint(
            ['actor'], ['person.id'], name=op.f('fk_decision_event_actor_person')
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_decision_event')),
    )
    op.create_index(
        op.f('ix_decision_event_decision_id'), 'decision_event', ['decision_id']
    )


def downgrade() -> None:
    op.execute(
        "UPDATE decision SET status = CASE WHEN superseded_by IS NULL"
        " THEN 'confirmed' ELSE 'superseded' END WHERE status = 'retired'"
    )
    op.drop_index(op.f('ix_decision_event_decision_id'), table_name='decision_event')
    op.drop_table('decision_event')
