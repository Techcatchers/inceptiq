"""A project's owner: ``project.created_by``, the person who created
it, shown on the business profile so people know whom to ask about the project.

Older projects are backfilled from the first connection's login (matched to a person
in the org, case-insensitive), else the first CR's requester, else left null ("not
recorded"). A person is never deleted, so the key only ever sets null by hand.

Revision ID: 0031
Revises: 0030
Created: 2026-11-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0031'
down_revision: str | None = '0030'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKFILL = """
UPDATE project p SET created_by = coalesce(
    (SELECT person.id FROM connection c
       JOIN person ON person.org_id = p.org_id AND lower(person.login) = lower(c.created_by)
      WHERE c.project_id = p.id ORDER BY c.created_at, c.id LIMIT 1),
    (SELECT cr.owner_id FROM cr WHERE cr.project_id = p.id
      ORDER BY cr.created_at, cr.id LIMIT 1)
)
"""


def upgrade() -> None:
    op.add_column(
        'project',
        sa.Column(
            'created_by',
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey('person.id', ondelete='SET NULL'),
            nullable=True,
        ),
    )
    op.execute(BACKFILL)


def downgrade() -> None:
    op.drop_column('project', 'created_by')
