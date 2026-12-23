"""Follow-up notices' per-person state (ADR 0015 §13): seen and dismissed. The notices
are derived from the parent's events (``core.cr.notices``); the caller checks a notice
is the person's before writing. Writes flush; the caller commits."""

import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import NoticeStateTable
from core.db.cr_rows import NoticeStateRow


async def states(
    session: AsyncSession, person_id: uuid.UUID, event_ids: Collection[int]
) -> dict[int, NoticeStateRow]:
    """The person's state for each of these notices that has one."""
    if not event_ids:
        return {}
    rows = await session.scalars(
        select(NoticeStateTable).where(
            NoticeStateTable.person_id == person_id,
            NoticeStateTable.event_id.in_(event_ids),
        )
    )
    return {r.event_id: NoticeStateRow.model_validate(r) for r in rows}


async def mark_seen(
    session: AsyncSession,
    org_id: uuid.UUID,
    person_id: uuid.UUID,
    event_ids: Collection[int],
) -> int:
    """Stamp ``seen_at`` once on each; returns how many were newly marked (a repeat
    marks none)."""
    if not event_ids:
        return 0
    now = func.now()
    upsert = insert(NoticeStateTable).values(
        [
            {"person_id": person_id, "event_id": e, "org_id": org_id, "seen_at": now}
            for e in sorted(set(event_ids))
        ]
    )
    result = await session.execute(
        upsert.on_conflict_do_update(
            index_elements=[NoticeStateTable.person_id, NoticeStateTable.event_id],
            set_={"seen_at": now},
            where=NoticeStateTable.seen_at.is_(None),
        ).returning(NoticeStateTable.event_id)
    )
    marked = len(result.all())
    await session.flush()
    return marked


async def set_dismissed(
    session: AsyncSession,
    org_id: uuid.UUID,
    person_id: uuid.UUID,
    event_id: int,
    *,
    dismissed: bool,
) -> None:
    """Dismiss (keeping the first time) or restore (Undo: clear ``dismissed_at``).
    Dismissing also counts as seen. Safe to repeat."""
    now = func.now()
    first = func.coalesce(NoticeStateTable.dismissed_at, now)
    upsert = insert(NoticeStateTable).values(
        person_id=person_id,
        event_id=event_id,
        org_id=org_id,
        seen_at=now,
        dismissed_at=now if dismissed else None,
    )
    await session.execute(
        upsert.on_conflict_do_update(
            index_elements=[NoticeStateTable.person_id, NoticeStateTable.event_id],
            set_={
                "dismissed_at": first if dismissed else None,
                "seen_at": func.coalesce(NoticeStateTable.seen_at, now),
            },
        )
    )
    await session.flush()
