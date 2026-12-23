"""Database records (ADR 0013 §10): ``node.kind`` also takes ``table``, a connected
database's tables (no code-only columns, as a planning row); ``connection.secrets``, a
credentials connection's secret fields as a JSON object; and ``db_file``, a
connection's uploaded database file, kept off ``connection`` and deleted with it; and
``connection.details``, a credentials connection's facts for admins (§9).

The downgrade drops ``db_file``, ``connection.secrets`` and ``connection.details``,
deletes the table rows, then narrows the kinds back.

Numbering: 0015, after ADR 0012's ``0011_simulation`` to ``0014_simulation_basis``.

Revision ID: 0015
Revises: 0014
Created: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TICKETS = "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action', 'issue', 'component')"
NODE = "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action', 'issue', 'component', 'table')"


def _node_kinds(kinds: str) -> None:
    op.drop_constraint(op.f('ck_node_kind'), 'node', type_='check')
    op.create_check_constraint(op.f('ck_node_kind'), 'node', f'kind IN {kinds}')


def upgrade() -> None:
    _node_kinds(NODE)
    op.add_column('connection', sa.Column('secrets', sa.Text(), nullable=True))
    op.add_column(
        'connection',
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_table(
        'db_file',
        sa.Column('connection_id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('sha256', sa.Text(), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.Column('uploaded_by', sa.Text(), nullable=False),
        sa.Column(
            'uploaded_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ['connection_id'],
            ['connection.id'],
            name=op.f('fk_db_file_connection_id_connection'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['org_id'],
            ['org.id'],
            name=op.f('fk_db_file_org_id_org'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('connection_id', name=op.f('pk_db_file')),
    )


def downgrade() -> None:
    op.drop_table('db_file')
    op.drop_column('connection', 'details')
    op.drop_column('connection', 'secrets')
    op.execute(f'DELETE FROM node WHERE kind NOT IN {TICKETS}')
    _node_kinds(TICKETS)
