"""Making a CR (ADR 0004 §7; split from ``core.api.crs``): Home's
composer posts here. The mentions must be the org's departments and the project's
people, and a new CR needs a connection to read against."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from core.api.deps import (
    CurrentOrg,
    CurrentPerson,
    CurrentProject,
    DbSession,
    Plugins,
    RequestTrace,
)
from core.api.problems import FOLLOW_REFUSED, INVALID, documented
from core.cr import intake, views
from core.cr.bundle import load
from core.cr.schemas import MAX_MENTIONS, Accepted, CrIn
from core.db import Session
from core.db.repos import business_users, connections, departments
from core.db.rows import Org, Person, Project
from core.integrations import ticket_view, tickets
from core.integrations.registry import Registry

IdempotencyKey = Annotated[
    str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)
]
router = APIRouter(prefix="/api", tags=["crs"], responses=INVALID)

NOT_CONNECTED = (
    "Connect a system to this project first: LOGIQ reads a request against what it's"
    " connected to"
)


async def mentioned(
    session: Session, org: Org, project: Project, person: Person, body: CrIn
) -> list[uuid.UUID]:
    """The people the composer mentioned, the caller's own ID dropped.

    Raises:
        HTTPException: 422 for a department that isn't the org's, someone who isn't
            one of the project's business users, or more than ``MAX_MENTIONS``.
    """
    known = {d.id for d in await departments.list_departments(session, org.id)}
    if set(body.auto_route_departments) - known:
        raise HTTPException(status_code=422, detail="Not one of the org's departments")
    people = [p for p in body.auto_route_people if p != person.id]
    if len(body.auto_route_departments) + len(people) > MAX_MENTIONS:
        detail = f"Mention at most {MAX_MENTIONS} departments and people in all"
        raise HTTPException(status_code=422, detail=detail)
    members = await business_users.list_members(session, org.id, project.id)
    if set(people) - {p.id for p in members if p.departments}:
        raise HTTPException(status_code=422, detail="Not one of the project's people")
    return people


async def from_ticket(
    session: Session, registry: Registry, project: Project, body: CrIn
) -> tuple[tickets.ExternalRef | None, str]:
    """The ticket the request is attached to, and the text to record. Exactly one of
    the two paths runs, so they can never disagree:

    - **Attach** (``body.ticket``, ADR 0004 §10 row 13 amended 26 Nov 2026): the
      ticket is read back from the project's synced rows, and the text is the
      requester's own, as typed. The link is where the request came from, not where
      its words come from.
    - **A pasted key or URL** (``tickets.resolve``), only when nothing is attached:
      the system is read and the ticket's own text is the request, as before.

    Raises:
        OutOfScopeError: The attached ticket isn't one the project has synced, or the
            pasted one is outside its scope.
    """
    if body.ticket is not None:
        attached = await ticket_view.attached(
            session,
            registry,
            project.id,
            system=body.ticket.system,
            key=body.ticket.key,
        )
        return attached, body.text
    item = await tickets.resolve(registry, project, body.text)
    return (item.ref, item.text) if item else (None, body.text)


async def refuse_unconnected(session: Session, project: Project) -> None:
    """A new CR on a project with no connection: roll ``submit``'s writes back.
    Called only when ``submit`` created one, so a replay still returns its CR.

    Raises:
        HTTPException: 409, with ``NOT_CONNECTED``.
    """
    if not await connections.list_connections(session, project.id):
        await session.rollback()
        raise HTTPException(status_code=409, detail=NOT_CONNECTED)


@router.post(
    "/projects/{project_id}/crs",
    operation_id="create_cr",
    status_code=202,
    responses=documented(404) | FOLLOW_REFUSED,
)
async def create_cr(  # noqa: PLR0913, PLR0917 - FastAPI dependencies
    body: CrIn,
    project: CurrentProject,
    org: CurrentOrg,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
    registry: Plugins,
    idempotency_key: IdempotencyKey = None,
) -> Accepted:
    """Record the request and queue LOGIQ; answers before the model is called. The same
    ``Idempotency-Key`` in a project gives the same CR, and is a 422 with other text;
    a replay re-queues a run that hasn't finished. ``from_suggestion`` marks that
    starter suggestion used and links it; one the project no longer holds (or never
    did) is left unlinked, and the CR is made all the same. ``auto_route_departments``
    is 422 for a department that isn't the org's, ``auto_route_people`` for someone who
    isn't one of the project's business users (the caller's own ID is ignored); more
    than ``MAX_MENTIONS`` departments and people in all is 422 too. Text
    that is one ticket key or URL makes the CR from that ticket, owned by the caller,
    or gives the CR already made from it; 422 when the project's ticket scope doesn't
    hold it (ADR 0011 §5). ``ticket`` (Attach, ADR 0004 §10 row 13 amended 26 Nov
    2026) links the CR to that ticket while keeping the text as typed, and is a 422
    for a ticket the project hasn't synced; a ticket that already has a CR gives that
    CR back, as a second paste does, so no sync of it ever opens a second one.
    409 when it would make a CR on a project with no
    connection (``refuse_unconnected``): LOGIQ reads a request against the systems it's
    connected to, so with none there's nothing to read; a replay of a CR already made
    still returns it. Any connection counts, ``needs_reconnect`` or failing included: a row exists
    only while connected (Disconnect deletes it), and it keeps what was indexed.
    ``follows`` (Change this, ADR 0015 §2) is 422 for a CR that isn't this project's,
    and 409 while it's archived, not approved for development, wholly replaced, or has
    an open follow-up (an archived one included), with the message to show."""
    people = await mentioned(session, org, project, person, body)
    try:
        ref, text = await from_ticket(session, registry, project, body)
    except tickets.OutOfScopeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    # Change this's refusals are problems with their own types (core.api.problems).
    cr, created = await intake.submit(
        session,
        org.id,
        project,
        person,
        text,
        idempotency_key,
        from_suggestion=body.from_suggestion,
        auto_route_departments=body.auto_route_departments,
        auto_route_people=people,
        external=ref,
        follows=body.follows,
    )
    same = (
        (cr.external_system, cr.external_key) == (ref.system, ref.key)
        if ref
        else cr.text == body.text
    )
    if not created and not same:
        raise HTTPException(
            status_code=422, detail="This Idempotency-Key was used for another request"
        )
    if created:
        await refuse_unconnected(session, project)
    await session.commit()
    run = (await load(session, cr)).run
    if created or (run is not None and run.ended_at is None):
        await intake.enqueue(
            cr.id, request_id=trace.request_id, traceparent=trace.traceparent
        )
    return Accepted(id=cr.id, status=views.status_of(cr))
