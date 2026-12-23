"""Follow-up notices (ADR 0015 §13): ``notice_state``, one person's seen and dismissed
state for one notice. Notices themselves are derived from the parent CR's ledger
events (``followed_up``, ``contract_replaced``), so the notice's ID is its event's ID.

Revision ID: 0027
Revises: 0026
Created: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0027'
down_revision: str | None = '0026'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'notice_state',
        sa.Column('person_id', sa.Uuid(), nullable=False),
        sa.Column('event_id', sa.BigInteger(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('seen_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('dismissed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ['person_id'], ['person.id'], name=op.f('fk_notice_state_person_id_person'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['event_id'], ['event.id'], name=op.f('fk_notice_state_event_id_event'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['org_id'], ['org.id'], name=op.f('fk_notice_state_org_id_org'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('person_id', 'event_id', name=op.f('pk_notice_state')),
    )
    # The primary key leads with the person: an event's cascade needs its own index.
    op.create_index(op.f('ix_notice_state_event_id'), 'notice_state', ['event_id'])


def downgrade() -> None:
    op.drop_table('notice_state')
