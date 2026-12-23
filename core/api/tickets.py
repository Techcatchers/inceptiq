"""The composer's waiting tickets (ADR 0011 §5; ADR 0004 §10 row 13, amended 26 Nov
2026): Attach opens a picker over the project's synced tickets that aren't a request
yet, and the chosen one fills the composer.

A read of stored rows only: no system is called, so the picker opens at once. Editors
and admins only, since only they can send a request (``require_editor``)."""

from fastapi import APIRouter, Depends

from core.api.auth.deps import require_editor
from core.api.deps import CurrentProject, DbSession, Plugins
from core.api.problems import INVALID, documented
from core.integrations.ticket_view import TicketsOut, listing

router = APIRouter(
    prefix="/api",
    tags=["tickets"],
    responses=INVALID,
    dependencies=[Depends(require_editor)],
)


@router.get(
    "/projects/{project_id}/tickets",
    operation_id="list_tickets",
    responses=documented(403, 404),
)
async def list_tickets(
    project: CurrentProject, session: DbSession, plugins: Plugins
) -> TicketsOut:
    """The project's synced tickets that no change request was made from, the ones
    changed most recently in their system first, at most ``limit`` of them; ``waiting``
    says how many there are in all. A ticket that already has a CR is left out, its CR
    archived or not: attaching it again would only give that CR back.

    ``state`` is what Attach should be: ``ready``, ``none_waiting`` (a ticket system is
    connected, nothing is waiting) or ``not_connected`` (the project has none), so the
    web never reads a reason out of an empty list. 403 for a viewer, who can't send a
    request."""
    return await listing(session, plugins, project.id)
