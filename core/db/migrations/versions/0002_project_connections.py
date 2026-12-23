"""Connections belong to one project and keep their tokens (ADR 0003 §6):
``connection`` gains ``project_id``, the tokens, the scope columns from
``project_integration`` (which is dropped), ``created_at``, ``tenant`` and the
reconnect request.

Existing connections have no project and no token, so both directions delete them:
an admin reconnects.

Revision ID: 0002
Revises: 0001
Created: 2026-11-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCOPE_DEFAULT = sa.text('\'{"all": false, "resources": []}\'::jsonb')
EMPTY_OBJECT = sa.text("'{}'::jsonb")


def upgrade() -> None:
    op.execute('DELETE FROM connection')
    op.drop_table('project_integration')
    op.drop_constraint(op.f('uq_connection_org_id_plugin_id_external_id'), 'connection', type_='unique')
    op.drop_constraint(op.f('ck_connection_health'), 'connection', type_='check')
    op.add_column('connection', sa.Column('project_id', sa.Uuid(), nullable=False))
    op.add_column('connection', sa.Column('plugin_version', sa.Text(), nullable=False))
    op.add_column('connection', sa.Column('access_token', sa.Text(), nullable=True))
    op.add_column('connection', sa.Column('refresh_token', sa.Text(), nullable=True))
    op.add_column('connection', sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('connection', sa.Column('refresh_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('connection', sa.Column('scope', postgresql.JSONB(astext_type=sa.Text()), server_default=SCOPE_DEFAULT, nullable=False))
    op.add_column('connection', sa.Column('enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('connection', sa.Column('sync', postgresql.JSONB(astext_type=sa.Text()), server_default=EMPTY_OBJECT, nullable=False))
    op.add_column('connection', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('connection', sa.Column('tenant', sa.Text(), nullable=True))
    op.add_column('connection', sa.Column('reconnect_requested_by', sa.Text(), nullable=True))
    op.add_column('connection', sa.Column('reconnect_requested_at', sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(op.f('fk_connection_project_id_project'), 'connection', 'project', ['project_id'], ['id'], ondelete='CASCADE')
    op.create_unique_constraint(op.f('uq_connection_project_id_plugin_id'), 'connection', ['project_id', 'plugin_id'])
    op.create_check_constraint(op.f('ck_connection_health'), 'connection', "health IN ('ok', 'failed', 'needs_reconnect')")


def downgrade() -> None:
    op.execute('DELETE FROM connection')
    op.drop_constraint(op.f('ck_connection_health'), 'connection', type_='check')
    op.drop_constraint(op.f('uq_connection_project_id_plugin_id'), 'connection', type_='unique')
    op.drop_constraint(op.f('fk_connection_project_id_project'), 'connection', type_='foreignkey')
    for column in ('reconnect_requested_at', 'reconnect_requested_by', 'tenant', 'created_at', 'sync', 'enabled', 'scope', 'refresh_expires_at', 'expires_at', 'refresh_token', 'access_token', 'plugin_version', 'project_id'):
        op.drop_column('connection', column)
    op.create_check_constraint(op.f('ck_connection_health'), 'connection', "health IN ('ok', 'failed')")
    op.create_unique_constraint(op.f('uq_connection_org_id_plugin_id_external_id'), 'connection', ['org_id', 'plugin_id', 'external_id'])
    op.create_table('project_integration',
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('connection_id', sa.Uuid(), nullable=False),
    sa.Column('plugin_id', sa.Text(), nullable=False),
    sa.Column('plugin_version', sa.Text(), nullable=False),
    sa.Column('scope', postgresql.JSONB(astext_type=sa.Text()), server_default=SCOPE_DEFAULT, nullable=False),
    sa.Column('enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('sync', postgresql.JSONB(astext_type=sa.Text()), server_default=EMPTY_OBJECT, nullable=False),
    sa.ForeignKeyConstraint(['connection_id'], ['connection.id'], name=op.f('fk_project_integration_connection_id_connection'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_project_integration_project_id_project'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('project_id', 'connection_id', name=op.f('pk_project_integration'))
    )
