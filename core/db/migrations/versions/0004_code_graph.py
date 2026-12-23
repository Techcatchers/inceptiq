"""The code graph (ADR 0005 §2 and §6): ``node`` and ``edge``, loaded per repo at each
sync, and ``code_author``, the org's commit authors by email hash.

Revision ID: 0004
Revises: 0003
Created: 2026-11-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMPTY = sa.text("'{}'::jsonb")
STATUS = "('unknown', 'member', 'external_accountable', 'external_not_accountable')"


def upgrade() -> None:
    op.create_table('node',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('connection_id', sa.Uuid(), nullable=False),
    sa.Column('system', sa.Text(), nullable=False),
    sa.Column('object', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('ref', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('symbol_kind', sa.Text(), nullable=True),
    sa.Column('path', sa.Text(), nullable=False),
    sa.Column('start_line', sa.Integer(), nullable=False),
    sa.Column('end_line', sa.Integer(), nullable=False),
    sa.Column('signature', sa.Text(), nullable=True),
    sa.Column('docstring', sa.Text(), nullable=True),
    sa.Column('language', sa.Text(), nullable=False),
    sa.Column('is_test', sa.Boolean(), nullable=False),
    sa.Column('attrs', postgresql.JSONB(astext_type=sa.Text()), server_default=EMPTY, nullable=False),
    sa.Column('source_version', sa.Text(), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("kind IN ('file', 'symbol')", name=op.f('ck_node_kind')),
    sa.ForeignKeyConstraint(['connection_id'], ['connection.id'], name=op.f('fk_node_connection_id_connection'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_node_org_id_org'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_node_project_id_project'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_node')),
    sa.UniqueConstraint('project_id', 'system', 'ref', name=op.f('uq_node_project_id_system_ref'))
    )
    op.create_index(op.f('ix_node_project_id_path'), 'node', ['project_id', 'path'], unique=False)
    op.create_table('edge',
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('src', sa.BigInteger(), nullable=False),
    sa.Column('dst', sa.BigInteger(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('attrs', postgresql.JSONB(astext_type=sa.Text()), server_default=EMPTY, nullable=False),
    sa.Column('source_version', sa.Text(), nullable=False),
    sa.CheckConstraint("kind IN ('calls', 'contains', 'imports', 'implements')", name=op.f('ck_edge_kind')),
    sa.ForeignKeyConstraint(['dst'], ['node.id'], name=op.f('fk_edge_dst_node'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_edge_project_id_project'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['src'], ['node.id'], name=op.f('fk_edge_src_node'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('src', 'dst', 'kind', name=op.f('pk_edge'))
    )
    op.create_index(op.f('ix_edge_dst_kind'), 'edge', ['dst', 'kind'], unique=False)
    op.create_table('code_author',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('org_id', sa.Uuid(), nullable=False),
    sa.Column('identity_key', sa.Text(), nullable=False),
    sa.Column('display_name', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), server_default='unknown', nullable=False),
    sa.Column('person_id', sa.Uuid(), nullable=True),
    sa.Column('decided_by', sa.Uuid(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_id', sa.Text(), nullable=True),
    sa.CheckConstraint(f'status IN {STATUS}', name=op.f('ck_code_author_status')),
    sa.CheckConstraint("(status = 'member') = (person_id IS NOT NULL)", name=op.f('ck_code_author_member_has_person')),
    sa.ForeignKeyConstraint(['decided_by'], ['person.id'], name=op.f('fk_code_author_decided_by_person')),
    sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_code_author_org_id_org'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['person_id'], ['person.id'], name=op.f('fk_code_author_person_id_person')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_code_author')),
    sa.UniqueConstraint('org_id', 'identity_key', name=op.f('uq_code_author_org_id_identity_key'))
    )


def downgrade() -> None:
    op.drop_table('code_author')
    op.drop_index(op.f('ix_edge_dst_kind'), table_name='edge')
    op.drop_table('edge')
    op.drop_index(op.f('ix_node_project_id_path'), table_name='node')
    op.drop_table('node')
