"""The understand stage's front door (ADR 0004 §4): a request is recorded with a run
requested, and LOGIQ's run (``understand.py``) is queued for the worker. The enqueue
comes after the commit; the worker's startup re-enqueues any run a crash left between
them, and the queue key makes that safe."""

import uuid
from collections.abc import Sequence

from core import queue
from core.cr import explore, lineage, reread
from core.cr.bundle import as_person
from core.cr.reread import request_run
from core.cr.titling import title_of
from core.cr.understand import understand
from core.db import ConflictError, Session, session_scope
from core.db.cr_rows import CrRow, Json, NewEvent
from core.db.repos import crs, explorations, suggestions
from core.db.rows import Person, Project
from core.integrations.tickets import ExternalRef
from core.logging import get_logger

log = get_logger("core.cr")


async def _existing(
    session: Session,
    project: Project,
    idempotency_key: str | None,
    external: ExternalRef | None,
) -> CrRow | None:
    if external and (
        found := await crs.find_external(
            session, project.id, external.system, external.key
        )
    ):
        return found
    if idempotency_key:
        return await crs.find_cr(session, project.id, idempotency_key)
    return None


async def _followed_up(
    session: Session, cr: CrRow, parent_id: str, owner: Person
) -> None:
    await crs.add_event(
        session,
        cr.org_id,
        parent_id,
        NewEvent(
            type="followed_up",
            actor=as_person(owner.id),
            reason=f"Being changed in {cr.id}",
            data={"cr": cr.id},
        ),
    )
    log.info(
        "cr.follow_up_created",
        cr_id=cr.id,
        outcome="ok",
        attrs={"follows": parent_id},
    )


async def submit(  # noqa: PLR0913 - the request's parts, by name
    session: Session,
    org_id: uuid.UUID,
    project: Project,
    owner: Person,
    text: str,
    idempotency_key: str | None,
    *,
    from_suggestion: uuid.UUID | None = None,
    auto_route_departments: Sequence[uuid.UUID] = (),
    auto_route_people: Sequence[uuid.UUID] = (),
    external: ExternalRef | None = None,
    follows: str | None = None,
) -> tuple[CrRow, bool]:
    """Record the request as ``received``: the CR and its first event, in the caller's
    transaction. Returns the CR and whether it is new; the same ``idempotency_key`` in
    the project returns the CR it made. ``from_suggestion`` is marked used and kept
    on the CR (ADR 0009 §6); one the project doesn't hold (a regeneration replaced
    it, or it is another project's) still makes the CR, unlinked, and the
    ``cr.received`` line says so. A foreign ID is never stored. ``auto_route_departments``
    and ``auto_route_people`` (the caller drops the requester's own ID) are fixed here,
    at creation (ADR 0010 §4). ``external`` is the ticket it came from:
    the project's CR from that ticket, if any, is returned as not new, whoever owns it
    (ADR 0011 §5). It never goes through ``idempotency_key``, the client's alone: a
    key the project used before still returns its CR, which the caller compares.
    ``follows`` is the approved CR it changes (ADR 0015 §2), checked under its row
    lock (``lineage.parent_for``, which raises) and pinned at its closed version; the
    parent gets a ``followed_up`` event."""
    if found := await _existing(session, project, idempotency_key, external):
        return found, False
    pinned = await lineage.parent_for(session, project, follows) if follows else None
    link = from_suggestion
    if link and not await suggestions.mark_used(session, project.id, link):
        link = None
    try:
        cr = await crs.create_cr(
            session,
            org_id=org_id,
            project_id=project.id,
            owner_id=owner.id,
            title=title_of(text),
            text=text,
            status="received",
            idempotency_key=idempotency_key,
            from_suggestion_id=link,
            auto_route_departments=auto_route_departments,
            auto_route_people=auto_route_people,
            external=(external.system, external.key, external.url)
            if external
            else None,
            follows=(pinned.cr_id, pinned.version) if pinned else None,
        )
    except ConflictError:  # the same key or ticket, a moment ago, in another request
        found = await _existing(session, project, idempotency_key, external)
        if found is None:
            raise
        return found, False
    received: Json = (
        {"follows": {"cr": pinned.cr_id, "version": pinned.version}} if pinned else {}
    )
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="status_changed",
            actor=as_person(owner.id),
            to_status="received",
            data=received,
        ),
    )
    if pinned:
        await _followed_up(session, cr, pinned.cr_id, owner)
    await request_run(session, cr)
    attrs = {}
    if from_suggestion:  # a fixed word, never the ID or the text
        attrs["from_suggestion"] = "linked" if link else "not_found"
    log.info("cr.received", cr_id=cr.id, outcome="ok", attrs=attrs)
    if auto_route_people:  # counts only: never a login or a name
        mentioned = {"asked": 0, "people": len(auto_route_people)}
        log.info("cr.person_mentioned", cr_id=cr.id, outcome="ok", attrs=mentioned)
    return cr, True


HEARTBEAT_S = 60
"""A running ``understand`` reports in every 30 s; one silent for 60 s is swept and
re-enqueued by the worker's reconcile cron (ADR 0004 §4)."""


async def enqueue(
    cr_id: str, *, request_id: str | None = None, traceparent: str | None = None
) -> bool:
    """Queue LOGIQ for ``cr_id``; false when it is already queued or running. The
    request's ID and W3C ``traceparent`` ride along, so the run's logs join it."""
    return await queue.enqueue(
        understand,
        key=f"understand:{cr_id}",
        timeout_s=reread.JOB_TIMEOUT_S,
        heartbeat_s=HEARTBEAT_S,
        cr_id=cr_id,
        request_id=request_id,
        traceparent=traceparent,
    )


async def requeue(
    cr_id: str, *, request_id: str | None = None, traceparent: str | None = None
) -> bool:
    """``enqueue`` for a run the caller has just opened (a reply, an edit, Run again).
    A refusal (the key is still held) is logged, never silent; ``recover`` queues the
    open run later."""
    queued = await enqueue(cr_id, request_id=request_id, traceparent=traceparent)
    if not queued:
        log.warning(
            "queue.enqueue_refused",
            cr_id=cr_id,
            outcome="skipped",
            attrs={"key": f"understand:{cr_id}"},
        )
    return queued


async def recover() -> None:
    """The worker's startup and reconcile: re-enqueue every run requested and not
    finished, then every CR ready to explore or exploring (the key refuses one whose
    job is queued or running)."""
    async with session_scope() as session:
        waiting = await crs.unfinished_runs(session)
        exploring = await explorations.waiting_crs(session)
    for cr_id in waiting:
        await enqueue(cr_id)
    for cr_id in exploring:
        await explore.enqueue(cr_id)
