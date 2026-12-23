"""A simulation's ``refusals`` (ADR 0012 §3): why PROTOLAB's frame was refused twice
(``frame_invalid``), the last reply's problems as code's checks wrote them, at most 20
lines. They quote names and figures the model wrote, never a record's value. Null on
every other row and on rows written before this. Admins read them on Simulate.

The downgrade drops the column, values and all.

Numbering: ADR 0012 §12 plans ``0017_simulation_evaluation``; it becomes ``0018``.

Revision ID: 0017
Revises: 0016
Created: 2026-11-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("simulation", sa.Column("refusals", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("simulation", "refusals")
