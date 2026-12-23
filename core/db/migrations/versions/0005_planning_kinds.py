"""Planning models in the graph (ADR 0006 §3): ``node.kind`` also takes ``model``,
``module``, ``line_item``, ``list`` and ``action``, ``edge.kind`` also takes ``reads``,
and the code-only columns become nullable, since a planning row has no path or lines
(PRD 05 §2), while ``ck_node_code_columns`` still requires them on a file or a symbol.
No new column or table.

The downgrade deletes the planning rows first (their edges go by cascade), then narrows
the constraints back.

Revision ID: 0005
Revises: 0004
Created: 2026-11-13
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODE_NODE = "('file', 'symbol')"
CODE_EDGE = "('calls', 'contains', 'imports', 'implements')"
NODE = "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action')"
EDGE = "('calls', 'contains', 'imports', 'implements', 'reads')"
CODE_ONLY = ('path', 'start_line', 'end_line', 'language', 'is_test')
CODE_COLUMNS = f"kind NOT IN {CODE_NODE} OR (" + " AND ".join(
    f'{c} IS NOT NULL' for c in CODE_ONLY
) + ")"


def _checks(node: str, edge: str) -> None:
    for table, kinds in (('node', node), ('edge', edge)):
        name = op.f(f'ck_{table}_kind')
        op.drop_constraint(name, table, type_='check')
        op.create_check_constraint(name, table, f'kind IN {kinds}')


def upgrade() -> None:
    _checks(NODE, EDGE)
    for column in CODE_ONLY:
        op.alter_column('node', column, nullable=True)
    op.create_check_constraint(op.f('ck_node_code_columns'), 'node', CODE_COLUMNS)


def downgrade() -> None:
    op.drop_constraint(op.f('ck_node_code_columns'), 'node', type_='check')
    op.execute(f'DELETE FROM node WHERE kind NOT IN {CODE_NODE}')
    op.execute(f'DELETE FROM edge WHERE kind NOT IN {CODE_EDGE}')
    for column in CODE_ONLY:
        op.alter_column('node', column, nullable=False)
    _checks(CODE_NODE, CODE_EDGE)
