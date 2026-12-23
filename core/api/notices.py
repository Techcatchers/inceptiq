"""Follow-up notices (ADR 0015 §13): the bell's list, seen, dismiss and restore (Undo).
They are personal, so every POST is open to viewers (the gate's ``ANY_ROLE_POSTS``);
each handler acts only on a notice ``core.cr.notices`` derives for the caller."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from core.api.deps import CurrentOrg, CurrentPerson, CurrentProject, DbSession
from core.api.problems import INVALID, documented
from core.cr import notice_read
from core.cr.notice_schemas import NoticeItem, SeenIn

router = APIRouter(prefix="/api", tags=["notices"], responses=INVALID)
BIGINT = 2**63 - 1
NoticeId = Annotated[int, Path(ge=1, le=BIGINT)]
"""An event ID: a bigint, so a larger one is a 422, never Postgres' 500."""
NO_NOTICE = "No such notice"


@router.get("/notices", operation_id="get_notices", responses=documented(404))
async def get_notices(
    project: CurrentProject, person: CurrentPerson, session: DbSession
) -> list[NoticeItem]:
    """The caller's undismissed notices across the project's CRs, newest first; an
    archived parent's are left out. Not counted in the bell's number."""
    return await notice_read.listing(session, project.id, person.id)


@router.post(
    "/notices/seen",
    operation_id="mark_notices_seen",
    status_code=204,
    response_class=Response,
)
async def mark_notices_seen(
    body: SeenIn, org: CurrentOrg, person: CurrentPerson, session: DbSession
) -> Response:
    """Mark these notices seen (clears the bell's dot). An ID that isn't the caller's
    notice is ignored, never a 404, so a stale list can't fail the bell. Idempotent."""
    await notice_read.mark_seen(session, org.id, person.id, body.ids)
    await session.commit()
    return Response(status_code=204)


async def _dismiss(
    notice_id: int,
    org: CurrentOrg,
    person: CurrentPerson,
    session: DbSession,
    *,
    dismissed: bool,
) -> Response:
    if not await notice_read.dismiss(
        session, org.id, person.id, notice_id, dismissed=dismissed
    ):
        raise HTTPException(status_code=404, detail=NO_NOTICE)
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/notices/{notice_id}/dismiss",
    operation_id="dismiss_notice",
    status_code=204,
    response_class=Response,
    responses=documented(404),
)
async def dismiss_notice(
    notice_id: NoticeId, org: CurrentOrg, person: CurrentPerson, session: DbSession
) -> Response:
    """Hide it from the caller's bell and For you; 404 when it isn't their notice.
    Idempotent."""
    return await _dismiss(notice_id, org, person, session, dismissed=True)


@router.post(
    "/notices/{notice_id}/restore",
    operation_id="restore_notice",
    status_code=204,
    response_class=Response,
    responses=documented(404),
)
async def restore_notice(
    notice_id: NoticeId, org: CurrentOrg, person: CurrentPerson, session: DbSession
) -> Response:
    """Undo a dismiss: it shows again; 404 when it isn't the caller's notice.
    Idempotent."""
    return await _dismiss(notice_id, org, person, session, dismissed=False)
