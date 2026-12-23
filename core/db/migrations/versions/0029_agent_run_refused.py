"""Why a model call's replies were refused (CR-1073's Linker call):
``agent_run.refused``, one entry per refused reply, the last one's too, as our checks
or the schema worded it. It can quote the model's reply, so only the Timeline's call
(admins only) reads it, and it is never logged. Null on older rows. Its downgrade is
lossy: the problems stored go with the column.

Revision ID: 0029
Revises: 0028
Created: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0029'
down_revision: str | None = '0028'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'agent_run', sa.Column('refused', postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('agent_run', 'refused')
