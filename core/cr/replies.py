"""A reply on a CR (ADR 0008 §1, ADR 0010 §2, ADR 0011 §5): the one way a ``message``
event is posted, from the CR page or from a ticket. The caller commits, then queues
LOGIQ when ``reopened``: the job must not start before the reply is stored."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from core.cr import departments, loop, reread
from core.cr.bundle import as_person
from core.cr.reread_limits import capped
from core.cr.run_state import IN_RUN
from core.cr.schemas import MentionIn
from core.db import Session
from core.db.cr_rows import CrRow, EventRow, NewEvent
from core.db.repos import crs


@dataclass(frozen=True)
class Posted:
    event: EventRow
    reopened: bool
    """The reply opened a re-read: queue ``understand`` after the commit."""
    new: bool
    """False when ``dedupe`` matched a reply already posted: nothing was written."""


def _read(cr: CrRow, *, rereads: bool) -> bool:
    """LOGIQ reads the owner's reply: while a run reads replies, or it re-reads.
    Note: ``IN_RUN`` counts as read because the open run (or ``recover`` after its
    last pass) reads every owner reply; a run that then fails for good leaves the
    mark wrong. The upgrade: record the reply IDs a finished run read."""
    return rereads or cr.status in IN_RUN


async def post(  # noqa: PLR0913 - the reply's parts, by name
    session: Session,
    cr: CrRow,
    author_id: uuid.UUID,
    text: str,
    *,
    dedupe: str | None = None,
    source_system: str | None = None,
    mentions: Sequence[MentionIn] = (),
) -> Posted:
    """Store the reply with the CR row locked; the owner's reply while the CR waits on
    clarification reopens it for a re-read (ADR 0008 §1). A ``message`` event whose
    ``data.dedupe`` matches ``dedupe`` is returned instead, unchanged. ``mentions``
    (the owner's only: the caller checks) ask those departments and people (ADR 0010
    §2, ADR 0014 §5).
    ``source_system`` is the plugin the text came from. An owner reply records
    ``data.read``, whether LOGIQ reads it, so the page can say "stored, not re-read";
    anyone else's has none: LOGIQ never reads it."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    if locked is None:
        msg = f"no CR {cr.id}"
        raise LookupError(msg)
    events = await crs.list_events(session, locked.id)
    if dedupe is not None:
        for event in events:
            if event.type == "message" and event.data.get("dedupe") == dedupe:
                return Posted(event=event, reopened=False, new=False)
    data: dict[str, JsonValue] = {"text": text}
    if mentions:
        locked, data["mentions"] = await departments.mention(session, locked, mentions)
    author = as_person(author_id)
    triggers = reread.triggers(locked, author)
    if author == as_person(locked.owner_id):
        room = not capped(events)
        data["read"] = _read(locked, rereads=triggers and room)
    if dedupe is not None:
        data["dedupe"] = dedupe
    if source_system is not None:
        data["source_system"] = source_system
    event = await crs.add_event(
        session,
        locked.org_id,
        locked.id,
        NewEvent(type="message", actor=author, data=data),
    )
    if (
        mentions and locked.status == "awaiting_approvals"
    ):  # a signer it adds supersedes
        await loop.settle(session, locked, actor=author)
    reopened = await reread.request(session, locked) if triggers else None
    return Posted(event=event, reopened=reopened is not None, new=True)
