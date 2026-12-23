"""Follow-up notices' reads and writes (ADR 0015 §13): load what ``notices`` derives
from, apply the caller's seen and dismissed state, and write it. A notice is the
caller's only if ``notices.cards`` derives it for them now: an ID that isn't is ignored
by seen and refused by dismiss and restore.

Note: a full ``Bundle`` per parent CR, as ``get_inbox`` does; a projection of the
parents' notice events if a project holds hundreds of follow-ups."""

import uuid
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from core.cr import notices, views
from core.cr.bundle import Bundle, as_person, load
from core.cr.for_you import ForYou
from core.cr.notice_schemas import (
    FollowUpStartedCard,
    Notice,
    NoticeCard,
    NoticeItem,
    ReplacedNotice,
    StartedNotice,
)
from core.db import Session
from core.db.cr_rows import CrRow
from core.db.repos import contracts, crs, simulations
from core.db.repos import notices as states
from core.logging import get_logger

log = get_logger("core.cr")


class _Titled(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    title: str


class _Frame(BaseModel):
    """A pinned frame's scenario titles, whatever else it holds."""

    model_config = ConfigDict(extra="ignore")
    scenarios: list[_Titled] = Field(default_factory=list[_Titled])


async def related(session: Session, bundle: Bundle) -> notices.Related:
    """The rows the parent's notice events name, and its replaced versions' scenario
    titles."""
    cr_ids, keys = notices.named(bundle.cr.id, bundle.events)
    rows = {i: r for i in sorted(cr_ids) if (r := await crs.get_cr(session, i))}
    versions = {
        k: v for k in sorted(keys) if (v := await contracts.version(session, *k))
    }
    titles: dict[notices.VersionKey, dict[str, str]] = {}
    for key, v in versions.items():
        if key[0] != bundle.cr.id:
            continue
        found = await simulations.frame_records(session, v.simulation_id)  # no runs
        if found is not None and found[0] is not None:
            frame = _Frame.model_validate(found[0])
            titles[key] = {s.id: s.title for s in frame.scenarios}
    return notices.Related(crs=rows, versions=versions, titles=titles)


async def _mine(
    session: Session, bundle: Bundle, person_id: uuid.UUID
) -> list[tuple[NoticeCard, bool]]:
    """The caller's undismissed notices on this parent, newest first, with seen."""
    found = notices.cards(bundle, await related(session, bundle), person_id)
    held = await states.states(session, person_id, [c.id for c in found])
    return [
        (c, s is not None and s.seen_at is not None)
        for c in found
        if (s := held.get(c.id)) is None or s.dismissed_at is None
    ]


async def for_you(session: Session, cr: CrRow, person_id: uuid.UUID) -> ForYou:
    """``views.for_you`` with the caller's notices first (the parent's focus card)."""
    bundle = await load(session, cr)
    mine = [c for c, _ in await _mine(session, bundle, person_id)]
    return views.for_you(bundle, person_id, mine)


def _notice(card: NoticeCard, seen: bool) -> Notice:
    values = {**dict(card), "seen": seen}
    if isinstance(card, FollowUpStartedCard):
        return StartedNotice.model_validate(values)
    return ReplacedNotice.model_validate(values)


async def listing(
    session: Session, project_id: uuid.UUID, person_id: uuid.UUID
) -> list[NoticeItem]:
    """The caller's undismissed notices across the project's CRs, newest first; an
    archived parent's are left out, as the inbox does."""
    items: list[NoticeItem] = []
    found = await crs.with_events(
        session,
        project_id,
        notices.TYPES,
        person_id=person_id,
        actor=as_person(person_id),
    )
    for cr_id in found:
        cr = await crs.get_cr(session, cr_id)
        if cr is None or cr.archived_at is not None:
            continue
        bundle = await load(session, cr)
        items += [
            NoticeItem(
                cr_id=cr.id,
                cr_title=cr.title,
                project_id=cr.project_id,
                notice=_notice(card, seen),
            )
            for card, seen in await _mine(session, bundle, person_id)
        ]
    return sorted(items, key=lambda i: (i.notice.at, i.notice.id), reverse=True)


async def _owned(
    session: Session, org_id: uuid.UUID, person_id: uuid.UUID, ids: Sequence[int]
) -> list[tuple[CrRow, NoticeCard]]:
    """Those of ``ids`` that are the caller's notices now, dismissed or not."""
    by_cr: dict[str, set[int]] = {}
    for e in await crs.get_events(session, sorted(set(ids))):
        if e.type in notices.TYPES:
            by_cr.setdefault(e.cr_id, set()).add(e.id)
    out: list[tuple[CrRow, NoticeCard]] = []
    for cr_id, wanted in sorted(by_cr.items()):
        cr = await crs.get_cr(session, cr_id)
        if cr is None or cr.org_id != org_id:
            continue
        bundle = await load(session, cr)
        found = notices.cards(bundle, await related(session, bundle), person_id)
        out += [(cr, c) for c in found if c.id in wanted]
    return out


async def mark_seen(
    session: Session, org_id: uuid.UUID, person_id: uuid.UUID, ids: Sequence[int]
) -> None:
    """Mark the caller's among ``ids`` seen; any other ID is ignored. Idempotent."""
    mine = [c.id for _, c in await _owned(session, org_id, person_id, ids)]
    count = await states.mark_seen(session, org_id, person_id, mine)
    log.info("notice.seen", outcome="ok", attrs={"count": count})


async def dismiss(
    session: Session,
    org_id: uuid.UUID,
    person_id: uuid.UUID,
    event_id: int,
    *,
    dismissed: bool,
) -> bool:
    """Dismiss the caller's notice, or restore it (Undo); False when it isn't theirs.
    Idempotent."""
    found = await _owned(session, org_id, person_id, [event_id])
    if not found:
        return False
    [(cr, card)] = found
    await states.set_dismissed(
        session, org_id, person_id, event_id, dismissed=dismissed
    )
    log.info(
        "notice.dismissed",
        cr_id=cr.id,
        outcome="ok",
        attrs={"kind": card.kind, "undone": not dismissed},
    )
    return True
