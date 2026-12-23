"""Tickets into CRs (ADR 0011 §5): the ticket sync hands each matching issue's news
here through its ``on_tickets`` seam (``core.integrations`` sits below ``core.cr``, so it
can't call us directly). An issue opens a CR owned by its mapped reporter; an edit or a
comment by the CR's owner is an owner reply (ADR 0008 §1); anyone else's text is posted
nowhere. One transaction per item; LOGIQ is queued after each commit."""

from collections.abc import Sequence

from core.cr import intake, replies
from core.db import Session, session_scope
from core.db.cr_rows import CrRow
from core.db.repos import connections, crs, profile
from core.db.rows import Person
from core.integrations.tickets import Received, TicketItem, Who
from core.logging import get_logger

log = get_logger("core.cr")


def _mapped(people: Sequence[Person], system: str, who: Who | None) -> Person | None:
    """The org person whose ``identities[system]`` is ``who``'s account."""
    if who is None:
        return None
    return next((p for p in people if p.identities.get(system) == who.account), None)


async def _reply(
    session: Session, cr: CrRow, people: Sequence[Person], item: TicketItem
) -> tuple[Received, bool]:
    """News about an issue a CR was made from: only its owner's text is posted."""
    key = item.ref.key
    if item.kind == "opened":
        return Received(key=key, outcome="unchanged", cr_id=cr.id), False
    author = _mapped(people, item.ref.system, item.author)
    if author is None or author.id != cr.owner_id:  # a pasted CR's reporter, too
        return Received(
            key=key, outcome="unchanged", reason="not_owner", cr_id=cr.id
        ), False
    posted = await replies.post(
        session,
        cr,
        author.id,
        item.text,
        dedupe=item.dedupe,
        source_system=item.ref.system,
    )
    unread = posted.event.data.get("read") is False
    if not posted.new:  # read again: say what it was, so a retried batch reports it
        reason = "stored_not_read" if unread else None
        return Received(key=key, outcome="unchanged", reason=reason, cr_id=cr.id), False
    reason = "stored_not_read" if unread else None
    return Received(
        key=key, outcome="updated", reason=reason, cr_id=cr.id
    ), posted.reopened


async def _one(session: Session, item: TicketItem) -> tuple[Received, bool]:
    """The item's outcome, and whether LOGIQ should be queued after the commit."""
    key, system = item.ref.key, item.ref.system
    found = await connections.connection_by_id(session, item.connection_id)
    project = found and await profile.get_project(
        session, found.org_id, found.project_id
    )
    if found is None or project is None:
        msg = f"no connection or project for {item.connection_id}"
        raise LookupError(msg)
    people = await profile.list_people(session, found.org_id)
    cr = await crs.find_external(session, project.id, system, key)
    if cr is not None:
        return await _reply(session, cr, people, item)
    reporter = _mapped(people, system, item.reporter)
    if reporter is None:  # never given to the admin: held until someone maps it
        return Received(key=key, outcome="held", reason="unmapped_reporter"), False
    if item.kind != "opened":  # news about an issue no CR was made from
        return Received(key=key, outcome="unchanged", reason="no_cr"), False
    cr, created = await intake.submit(
        session, found.org_id, project, reporter, item.text, None, external=item.ref
    )
    outcome = "created" if created else "unchanged"
    return Received(key=key, outcome=outcome, cr_id=cr.id), created


async def receive(items: Sequence[TicketItem]) -> list[Received]:
    """Each item's outcome, in order. An item that raises stops the batch: those
    before it are committed, and the sync reads the rest again (its cursor moves only
    past what was returned). An edit or comment about an issue with no CR is ``held``
    (``unmapped_reporter``) while its reporter maps to nobody, else ``no_cr``."""
    out: list[Received] = []
    for item in items:
        async with session_scope() as session:
            got, run = await _one(session, item)
        if got.outcome == "held":
            log.info(
                "ticket.held",
                outcome="skipped",
                attrs={"reason": got.reason, "key": got.key},
            )
        else:
            log.info(
                "ticket.ingested",
                cr_id=got.cr_id,
                outcome="ok",
                attrs={"kind": item.kind, "outcome": got.outcome, "reason": got.reason},
            )
        if run and got.cr_id:
            await (intake.enqueue if got.outcome == "created" else intake.requeue)(
                got.cr_id
            )
        out.append(got)
    return out
