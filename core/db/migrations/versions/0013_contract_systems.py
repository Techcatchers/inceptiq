"""A contract pins what PACTIQ built from its simulation (ADR 0012 §3b, §7, §9):
``drafts`` (per system: kind, changes, assertions, why, decisions), ``proposed`` (the
proposed objects the canonical run reads, per system, with their sha256), ``systems``
(the systems touched, with roles and objects: the same list risk counts) and
``untouched`` (connected systems the change doesn't touch, with why). 0011 named the
first two and left them out.

The downgrade drops the four columns, values and all.

Numbering: ADR 0013's database migration is also on a branch as the next number;
whichever merges second renumbers its file and ``down_revision``.

Revision ID: 0013
Revises: 0012
Created: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("drafts", "proposed", "systems", "untouched")


def upgrade() -> None:
    for name in COLUMNS:
        op.add_column(
            "contract",
            sa.Column(
                name,
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'[]'::jsonb"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column("contract", name)
