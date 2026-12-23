"""Signed contracts as knowledge (ADR 0015 §7): a follow-up CR's link to the closed
contract version it changes, and the baseline snapshots.

- ``cr.follows_id`` and ``cr.follows_version``: both set or both null; the version is
  a real ``contract(cr_id, version)``. Both foreign keys are NO ACTION, ``DEFERRABLE
  INITIALLY DEFERRED`` (ADR 0014's precedent): checked at commit, so an org or project
  delete that cascades through a parent and its follow-up passes, while a parent
  deleted alone, its follow-up left behind, is refused. ``RESTRICT`` would refuse the
  cascade row by row.
- ``exploration.baselines`` and ``simulation.baselines``: ``[{cr, version, system,
  refs}]``, the snapshot each run took (§3); ``contract.inherits``: the frozen
  baselines and their results (§5). All ``jsonb NOT NULL DEFAULT '[]'``.

The downgrade sets the constraints immediate, then drops the five columns; the
``followed_up`` events stay.

Revision ID: 0025
Revises: 0024
Created: 2026-11-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0025'
down_revision: str | None = '0024'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BOTH = '(follows_id IS NULL) = (follows_version IS NULL)'
CHECK = 'ck_cr_follows_both_or_none'
FK_CR = 'fk_cr_follows_id_cr'
FK_VERSION = 'fk_cr_follows_id_contract'
BASELINES = (('exploration', 'baselines'), ('simulation', 'baselines'), ('contract', 'inherits'))


def upgrade() -> None:
    op.add_column('cr', sa.Column('follows_id', sa.Text(), nullable=True))
    op.add_column('cr', sa.Column('follows_version', sa.Integer(), nullable=True))
    op.create_check_constraint(op.f(CHECK), 'cr', BOTH)
    op.create_foreign_key(
        op.f(FK_CR), 'cr', 'cr', ['follows_id'], ['id'], deferrable=True, initially='DEFERRED'
    )
    op.create_foreign_key(
        op.f(FK_VERSION),
        'cr',
        'contract',
        ['follows_id', 'follows_version'],
        ['cr_id', 'version'],
        deferrable=True,
        initially='DEFERRED',
    )
    op.create_index(op.f('ix_cr_follows_id'), 'cr', ['follows_id'])
    for table, column in BASELINES:
        op.add_column(
            table,
            sa.Column(
                column,
                postgresql.JSONB(astext_type=sa.Text()),
                server_default=sa.text("'[]'::jsonb"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    op.execute('SET CONSTRAINTS ALL IMMEDIATE')  # no deferred check left on a dropped key
    for table, column in BASELINES:
        op.drop_column(table, column)
    op.drop_index(op.f('ix_cr_follows_id'), table_name='cr')
    op.drop_constraint(op.f(FK_VERSION), 'cr', type_='foreignkey')
    op.drop_constraint(op.f(FK_CR), 'cr', type_='foreignkey')
    op.drop_constraint(op.f(CHECK), 'cr', type_='check')
    op.drop_column('cr', 'follows_version')
    op.drop_column('cr', 'follows_id')
