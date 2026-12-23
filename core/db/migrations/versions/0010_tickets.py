"""Tickets (ADR 0011 §7): ``node.kind`` also takes ``issue`` and ``component``, a
ticket project's rows (no code-only columns, as a planning row); and a CR remembers
the ticket it came from in ``cr.external_system``, ``cr.external_key`` and
``cr.external_url``: all three or none (``ck_cr_external_all_or_none``), and one CR
per ticket in a project (``uq_cr_external``, partial, which external dedupe looks
up).

The downgrade deletes the ticket rows, then narrows the kinds back; the CRs stay,
without their ticket.

Revision ID: 0010
Revises: 0009
Created: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0010'
down_revision: str | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PLAN = "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action')"
NODE = "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action', 'issue', 'component')"
EXTERNAL = (
    "(external_system IS NULL) = (external_key IS NULL)"
    " AND (external_key IS NULL) = (external_url IS NULL)"
)
INDEX = 'uq_cr_external'
CHECK = 'ck_cr_external_all_or_none'


def _node_kinds(kinds: str) -> None:
    op.drop_constraint(op.f('ck_node_kind'), 'node', type_='check')
    op.create_check_constraint(op.f('ck_node_kind'), 'node', f'kind IN {kinds}')


def upgrade() -> None:
    _node_kinds(NODE)
    for column in ('external_system', 'external_key', 'external_url'):
        op.add_column('cr', sa.Column(column, sa.Text(), nullable=True))
    op.create_check_constraint(op.f(CHECK), 'cr', EXTERNAL)
    op.create_index(
        INDEX,
        'cr',
        ['project_id', 'external_system', 'external_key'],
        unique=True,
        postgresql_where=sa.text('external_key IS NOT NULL'),
    )


def downgrade() -> None:
    op.drop_index(INDEX, table_name='cr', postgresql_where=sa.text('external_key IS NOT NULL'))
    op.drop_constraint(op.f(CHECK), 'cr', type_='check')
    for column in ('external_url', 'external_key', 'external_system'):
        op.drop_column('cr', column)
    op.execute(f'DELETE FROM node WHERE kind NOT IN {PLAN}')
    _node_kinds(PLAN)
