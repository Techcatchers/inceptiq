"""Stop, edit and run again (ADR 0008 §6): the requirement owner or an org admin stops
LOGIQ's running stage, then edits the request or runs it again as written. Archive and
unarchive: the requester sets a CR aside and brings it back. The
rules are ``core.cr.cancel``'s and ``core.cr.archive``'s; these routes commit, then
abort or queue the jobs."""

from fastapi import APIRouter, HTTPException

from core.api.deps import CurrentCr, CurrentPerson, DbSession, RequestTrace
from core.api.problems import INVALID, documented
from core.cr import archive, cancel, intake, lineage, views
from core.cr.run_state import CANCELLED
from core.cr.schemas import Accepted, CrEditIn, CrOut
from core.db.repos import crs
from core.logging import get_logger

log = get_logger("core.api")
router = APIRouter(prefix="/api", tags=["crs"], responses=INVALID)


@router.post(
    "/crs/{cr_id}/cancel",
    operation_id="cancel_cr",
    responses=documented(403, 404, 409),
)
async def cancel_cr(cr: CurrentCr, person: CurrentPerson, session: DbSession) -> CrOut:
    """Stop LOGIQ's running stage: the owner or an admin (403 for anyone else); 409 when
    nothing is running. The CR goes on hold ("Cancelled by …") and can be edited or run
    again."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    try:
        stage = await cancel.cancel(session, locked, person)
    except cancel.NotAllowedError as refused:
        raise HTTPException(status_code=403, detail=str(refused)) from None
    except cancel.RefusedError as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None
    await session.commit()
    log.info(
        "agent.run_finished",
        cr_id=cr.id,
        outcome="skipped",
        error={"kind": CANCELLED},
        attrs={"stage": stage},
    )
    await cancel.abort_jobs(cr.id)  # returns once they have stopped
    fresh = await crs.get_cr(session, cr.id)
    assert fresh is not None  # noqa: S101 - nothing deletes a CR
    return await lineage.page(session, fresh, person)


@router.patch(
    "/crs/{cr_id}",
    operation_id="edit_cr",
    status_code=202,
    responses=documented(403, 404, 409),
)
async def edit_cr(
    body: CrEditIn,
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> Accepted:
    """Edit the request and run LOGIQ again from ``understanding``: the owner or an
    admin (403 for anyone else). A changed text after a cancel or a failed run, or
    while the CR waits on clarification with LOGIQ idle, until ``edit_locked_at``; it
    supersedes the questions nobody answered. The same text after a cancel is "Run
    again as written", locked or not. 409 otherwise: a changed text once locked, the
    same text after a failed run (that is Retry) or while waiting (that is a reply),
    or nothing cancelled, failed or waiting on clarification."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    try:
        await cancel.edit(session, locked, person, body.text)
    except cancel.NotAllowedError as refused:
        raise HTTPException(status_code=403, detail=str(refused)) from None
    except cancel.RefusedError as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None
    await session.commit()
    await intake.requeue(
        cr.id, request_id=trace.request_id, traceparent=trace.traceparent
    )
    fresh = await crs.get_cr(session, cr.id)
    assert fresh is not None  # noqa: S101 - nothing deletes a CR
    return Accepted(id=fresh.id, status=views.status_of(fresh))


@router.post(
    "/crs/{cr_id}/archive",
    operation_id="archive_cr",
    responses=documented(403, 404, 409),
)
async def archive_cr(cr: CurrentCr, person: CurrentPerson, session: DbSession) -> CrOut:
    """Archive the request: the requester only (403 for anyone else, an admin
    included); 409 when it is already archived, or finalized into a contract (approved
    for dev or later, or closed). A running stage is stopped first, as Stop does (the
    CR goes on hold, "Cancelled by …"), and PROTOLAB's simulation is aborted. While
    archived it is on the Archived list alone, nothing runs, and answers, replies and
    signatures are 409 (the signatures given stand)."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    try:
        done = await archive.archive(session, locked, person)
    except cancel.NotAllowedError as refused:
        raise HTTPException(status_code=403, detail=str(refused)) from None
    except cancel.RefusedError as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None
    await session.commit()
    log.info("cr.archived", cr_id=cr.id, outcome="ok")
    if done.stopped is not None:
        log.info(
            "agent.run_finished",
            cr_id=cr.id,
            outcome="skipped",
            error={"kind": CANCELLED},
            attrs={"stage": done.stopped},
        )
    await archive.stop_jobs(done.cr)  # returns once they have stopped
    return await lineage.page(session, done.cr, person)


@router.post(
    "/crs/{cr_id}/unarchive",
    operation_id="unarchive_cr",
    responses=documented(403, 404, 409),
)
async def unarchive_cr(
    cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> CrOut:
    """Bring an archived request back: the requester only (403 for anyone else, an
    admin included); 409 when it isn't archived. It enqueues nothing: what the archive
    stopped waits for the requester (Run again, or Try again on PROTOLAB), and anything
    only queued picks up again through the worker's recover. Sign-off resumes, and a
    version with nothing left to wait on closes now."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    try:
        back = await archive.unarchive(session, locked, person)
    except cancel.NotAllowedError as refused:
        raise HTTPException(status_code=403, detail=str(refused)) from None
    except cancel.RefusedError as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None
    await session.commit()
    log.info("cr.unarchived", cr_id=cr.id, outcome="ok")
    return await lineage.page(session, back, person)
