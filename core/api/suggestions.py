"""Home's starter suggestions (ADR 0009 §6). Any member reads them; the auth gate makes
every POST editor or above, so a viewer can neither refresh nor dismiss (403)."""

import uuid

from fastapi import APIRouter, HTTPException, Response

from core.api.deps import CurrentProject, DbSession, RequestTrace
from core.api.problems import INVALID, documented
from core.cr import suggest
from core.cr.suggest_view import SuggestionsOut, listing
from core.db.repos import suggestions

router = APIRouter(prefix="/api", tags=["suggestions"], responses=INVALID)


@router.get(
    "/projects/{project_id}/suggestions",
    operation_id="list_suggestions",
    responses=documented(404),
)
async def list_suggestions(
    project: CurrentProject, session: DbSession
) -> SuggestionsOut:
    """The stored suggestions whose cited nodes all still exist, and the last run's
    state. Never generates: a GET reads rows and the queue only."""
    return await listing(session, project.id)


@router.post(
    "/projects/{project_id}/suggestions/refresh",
    operation_id="refresh_suggestions",
    status_code=202,
    response_class=Response,
    responses=documented(403, 404, 409),
)
async def refresh_suggestions(project: CurrentProject, trace: RequestTrace) -> Response:
    """Queue a new run even if the graph hasn't changed; 409 while one is queued or
    running."""
    queued = await suggest.enqueue(
        project.id,
        force=True,
        request_id=trace.request_id,
        traceparent=trace.traceparent,
    )
    if not queued:
        raise HTTPException(status_code=409, detail="Suggestions are being prepared")
    return Response(status_code=202)


@router.post(
    "/projects/{project_id}/suggestions/{suggestion_id}/dismiss",
    operation_id="dismiss_suggestion",
    status_code=204,
    response_class=Response,
    responses=documented(403, 404),
)
async def dismiss_suggestion(
    suggestion_id: uuid.UUID, project: CurrentProject, session: DbSession
) -> Response:
    """Hide it for everyone in the project, for good: a later run doesn't bring back
    the same change type on the same cited entries. Safe to repeat."""
    if not await suggestions.dismiss(session, project.id, suggestion_id):
        raise HTTPException(status_code=404, detail="No such suggestion")
    await session.commit()
    return Response(status_code=204)


@router.delete(
    "/projects/{project_id}/suggestions/{suggestion_id}/dismiss",
    operation_id="undismiss_suggestion",
    status_code=204,
    response_class=Response,
    responses=documented(403, 404),
)
async def undismiss_suggestion(
    suggestion_id: uuid.UUID, project: CurrentProject, session: DbSession
) -> Response:
    """Undo a dismiss: it shows again, and a later run may replace it like any other.
    Safe to repeat."""
    if not await suggestions.undismiss(session, project.id, suggestion_id):
        raise HTTPException(status_code=404, detail="No such suggestion")
    await session.commit()
    return Response(status_code=204)
