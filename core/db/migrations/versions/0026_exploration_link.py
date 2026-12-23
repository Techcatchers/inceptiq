"""Business language to code (ADR 0016 §4): ``exploration.link``, LOGIQ's Linker's
checked areas and terms per repo, with the input hash and commits it is reused at.
Null on every older row and while the Linker hasn't run.

Numbered 0026, after ADR 0015's ``0025_contract_lineage``. The stored
shape is ``systems[{kind, …}]`` from the start, so ADR 0016's planning extension needs
no data migration.

Revision ID: 0026
Revises: 0025
Created: 2026-11-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0026'
down_revision: str | None = '0025'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'exploration',
        sa.Column('link', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('exploration', 'link')
