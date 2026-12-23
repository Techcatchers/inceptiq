"""A simulation's ``basis`` (ADR 0012 §4, §7): the fingerprint without kept records. When
only kept records changed since the latest ``ok`` simulation (same basis, another
fingerprint), PROTOLAB re-runs that simulation's frame and code on the new record set in
the sandbox, with no model call. Null on rows written before this: never reused.

The downgrade drops the column, values and all.

Numbering: ADR 0013's database migration is also on a branch as ``0014``; whichever
merges second renumbers its file and ``down_revision``.

Revision ID: 0014
Revises: 0013
Created: 2026-11-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("simulation", sa.Column("basis", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("simulation", "basis")
