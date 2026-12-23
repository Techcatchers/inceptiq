"""The Timeline's agent steps:
``agent_run`` says what each call was for (``purpose``, PROTOLAB's ``run``), how often
the Router tried it (``tries``), how many replies our checks refused and asked again
(``refusals``), and whether its ``ended_at`` is the call's own (``timed``).

Two kinds of row are backfilled ``timed = false``; their ``ended_at`` is never
rewritten:

- PROTOLAB before 0.7.0, which wrote every call's ``ended_at`` at the job's end;
- the Explorer's rows stamped inside the explore's finish rather than when the call
  returned (before b61d337): their ``ended_at`` is at or after that transaction's
  start, which the exploration's ``explored`` event carries (``now()``). A row written
  since ends when its call returned, before that transaction opens.

Revision ID: 0028
Revises: 0027
Created: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0028'
down_revision: str | None = '0027'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('agent_run', sa.Column('purpose', sa.Text(), nullable=True))
    op.add_column('agent_run', sa.Column('run', sa.SmallInteger(), nullable=True))
    op.add_column(
        'agent_run',
        sa.Column('tries', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    )
    op.add_column(
        'agent_run',
        sa.Column('refusals', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    )
    op.add_column(
        'agent_run',
        sa.Column('timed', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    )
    # Compared as numbers, so 0.10.0 would sort after 0.7.0; a version that isn't
    # dotted digits is left timed rather than guessed.
    op.execute(
        "UPDATE agent_run SET timed = false WHERE agent = 'PROTOLAB'"
        " AND version ~ '^[0-9]+(\\.[0-9]+)*$'"
        " AND string_to_array(version, '.')::int[] < ARRAY[0, 7, 0]"
    )
    op.execute(
        "UPDATE agent_run r SET timed = false FROM exploration x"
        " WHERE x.agent_run_id = r.id AND r.ended_at >= ("
        "SELECT min(e.at) FROM event e WHERE e.cr_id = x.cr_id AND e.type = 'explored'"
        " AND e.at >= x.started_at AND e.at <= x.ended_at)"
    )


def downgrade() -> None:
    for column in ('timed', 'refusals', 'tries', 'run', 'purpose'):
        op.drop_column('agent_run', column)
