"""A simulation may end ``no_logic`` (ADR 0012, Consequences): exploration found no
system holding the requirement's logic, so PROTOLAB says so as a finding (stored in the
``cells`` column) rather than inventing logic. An outcome, not an error.

The downgrade turns such rows into ``error`` with ``error_kind = 'no_logic'``, then
restores the narrower check.

Revision ID: 0012
Revises: 0011
Created: 2026-11-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0012'
down_revision: str | None = '0011'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = op.f('ck_simulation_outcome')  # already named: no convention prefix
WIDE = "outcome IS NULL OR outcome IN ('ok', 'no_logic', 'schema_invalid', 'error')"
NARROW = "outcome IS NULL OR outcome IN ('ok', 'schema_invalid', 'error')"


def upgrade() -> None:
    op.drop_constraint(NAME, 'simulation', type_='check')
    op.create_check_constraint(NAME, 'simulation', WIDE)


def downgrade() -> None:
    op.execute(
        "UPDATE simulation SET outcome = 'error', error_kind = 'no_logic'"
        " WHERE outcome = 'no_logic'"
    )
    op.drop_constraint(NAME, 'simulation', type_='check')
    op.create_check_constraint(NAME, 'simulation', NARROW)
