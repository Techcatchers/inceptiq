"""Show the runs while the evaluator scores (ADR 0012 §12.15, accepted 25 Nov):
``simulation.interim``, the provisional view written once both runs and Run 2's cases
are in and before the evaluator's calls, ``{frame, records, record_source, runs,
cells, picks, cases, baselines}``. Null on older rows and on any row that never
evaluated. Its downgrade is lossy: an open row's provisional view goes with it.

Revision ID: 0030
Revises: 0029
Created: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0030'
down_revision: str | None = '0029'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'simulation', sa.Column('interim', postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('simulation', 'interim')
