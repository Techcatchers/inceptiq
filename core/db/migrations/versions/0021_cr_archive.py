"""Archive a change request: a reversible flag, not a status.
``cr.archived_at`` and ``cr.archived_by`` (the requester who archived it) are both set
or both null (``ck_cr_archived_both_or_none``); the ``archived`` and ``unarchived``
events keep the history in the ledger.

The downgrade drops both columns, so an archived CR shows again; its events stay.

Revision ID: 0021
Revises: 0020
Created: 2026-11-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ARCHIVED = '(archived_at IS NULL) = (archived_by IS NULL)'
CHECK = 'ck_cr_archived_both_or_none'
FK = 'fk_cr_archived_by_person'


def upgrade() -> None:
    op.add_column('cr', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cr', sa.Column('archived_by', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f(FK), 'cr', 'person', ['archived_by'], ['id'])
    op.create_check_constraint(op.f(CHECK), 'cr', ARCHIVED)


def downgrade() -> None:
    op.drop_constraint(op.f(CHECK), 'cr', type_='check')
    op.drop_constraint(op.f(FK), 'cr', type_='foreignkey')
    op.drop_column('cr', 'archived_by')
    op.drop_column('cr', 'archived_at')
