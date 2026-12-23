"""``cr.auto_route_people``: the people the requester mentioned in Home's composer, as
reply mentions can. Each is tagged on the CR, and a rule question of
a department they're in goes straight to them. Empty on every CR made before it; the
downgrade drops the column, values and all.

Revision ID: 0020
Revises: 0018
Created: 2026-11-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0018"  # Note: 0019 is archive's, unmerged; rebase then
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cr",
        sa.Column(
            "auto_route_people",
            postgresql.ARRAY(sa.Uuid()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("cr", "auto_route_people")
