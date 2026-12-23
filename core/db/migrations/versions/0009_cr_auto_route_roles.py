"""Requester-first routing (ADR 0010 §4): ``cr.auto_route_roles``, the roles whose rule
questions go straight to their holders. Every existing CR reads empty: its open
questions keep their routing, and new ones are asked requester-first.

The downgrade returns ADR 0010's statuses to ones the old code reads: a ``proposed``
or ``stated`` question is ``asked`` again, and a ``stated`` decision is
``superseded``. Nothing is promoted to ``confirmed``: a rule the requester stated was
never approved.

Revision ID: 0009
Revises: 0008
Created: 2026-11-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0009'
down_revision: str | None = '0008'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('cr', sa.Column('auto_route_roles', postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"), nullable=False))


def downgrade() -> None:
    op.execute("UPDATE question SET status = 'asked' WHERE status IN ('proposed', 'stated')")
    op.execute("UPDATE decision SET status = 'superseded' WHERE status = 'stated'")
    op.drop_column('cr', 'auto_route_roles')
