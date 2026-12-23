"""A simulation's two-generator columns (ADR 0012 §12.10), all nullable ``jsonb``:

- ``cases``: Run 2's accepted ``Cases``, its failures, and the IDs dropped as duplicates;
- ``evaluation``: the evaluator's alias and version, its two orders (or the failure);
- ``picks``: one per system, the run picked, its verdict, who chose and the scores.

Null on every row written before this: ``picks`` falls back to ``canonical`` for every
system (``core.agents.protolab.pick.picked``). The downgrade drops the three columns,
values and all.

Revision ID: 0018
Revises: 0017
Created: 2026-11-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("cases", "evaluation", "picks")


def upgrade() -> None:
    for name in COLUMNS:
        op.add_column("simulation", sa.Column(name, JSONB(), nullable=True))


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column("simulation", name)
