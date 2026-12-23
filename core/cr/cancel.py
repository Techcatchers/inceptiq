"""Stop, edit and run again (ADR 0008 §6): the requirement owner or an org admin stops
LOGIQ's running stage, then edits the request or runs it again as written; or edits
it while it waits on clarification.

Both run in the caller's transaction with the CR row locked; the route commits, then
aborts or queues the jobs. A job that wakes after a cancel finds its run closed and
writes nothing (``understand._open``, ``explore._open``)."""

from core import queue
from core.cr.bundle import ARCHIVED, Bundle, as_person, load
from core.cr.explore_read import PREMISE_KEY
from core.cr.loop import move
from core.cr.question_states import ASKABLE, SUPERSEDED
from core.cr.reread import request_run
from core.cr.run_state import CANCELLED, may_steer, run_of, waits_for_words
from core.cr.titling import title_of
from core.db import Session
from core.db.cr_rows import CrRow, NewEvent, RunResult
from core.db.repos import crs, explorations, questions
from core.db.rows import Person
from core.logging import get_logger

log = get_logger("core.cr")


class NotAllowedError(Exception):
    """Only the requirement owner or an admin may do it: the API answers 403."""


class RefusedError(Exception):
    """Not now: the API answers 409."""


async def stop(session: Session, bundle: Bundle, person: Person, stage: str) -> CrRow:
    """Close the open run or exploration as ``cancelled_by_user``, record who did it,
    and put the CR on hold: a cancel, or an archive while a stage runs. The caller
    checked that ``stage`` is running and that ``person`` may stop it."""
    cr = bundle.cr
    stopped = RunResult(outcome="error", error_kind=CANCELLED)
    if bundle.run is not None and bundle.run.ended_at is None:
        await crs.finish_run(session, bundle.run.id, stopped)
    latest = bundle.explorations[0] if bundle.explorations else None
    if latest is not None and latest.ended_at is None:
        await explorations.finish(
            session, latest.id, outcome="error", error_kind=CANCELLED
        )
    actor, reason = as_person(person.id), f"Cancelled by {person.display_name}"
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="run_cancelled",
            actor=actor,
            reason=reason,
            data={"stage": stage, "from_status": cr.status},
        ),
    )
    return await move(session, cr, "on_hold", actor=actor, reason=reason)


async def cancel(session: Session, cr: CrRow, person: Person) -> str:
    """Stop the running stage (``stop``). Returns the stage stopped.

    Raises:
        NotAllowedError: ``person`` isn't the owner or an admin.
        RefusedError: nothing is running.
    """
    bundle = await load(session, cr)
    if not may_steer(bundle, person.id):
        msg = "Only the requirement owner or an admin stops a run"
        raise NotAllowedError(msg)
    run = run_of(bundle, person.id)
    if run.state != "running":
        msg = "Nothing is running"
        raise RefusedError(msg)
    await stop(session, bundle, person, run.stage)
    return run.stage


async def abort_jobs(cr_id: str) -> None:
    """After the cancel commits: stop the CR's queued or running jobs.

    Note: a key frees once the worker has stopped its job (about a second); a run
    again in that instant is queued by ``recover`` instead."""
    for key in (f"understand:{cr_id}", f"explore:{cr_id}"):
        await queue.abort(key)


async def edit(session: Session, cr: CrRow, person: Person, text: str) -> bool:
    """A changed text after a cancel or a failed run, or while the CR waits on
    clarification, or in business review after nothing linked (ADR 0016 §3), with
    LOGIQ idle, until approvals began; the same
    text after a cancel runs it again as written. A changed text closes the old
    wording's questions nobody answered (``ASKABLE``: routed, asked or proposed) as
    ``superseded``, named on the ``edited`` event; settled ones stand, and a disputed
    one stays for the owner to settle. The premise question goes whatever its status:
    it was about the old wording's claim about today, so the card shows the new
    wording's claim and the Explorer may ask afresh (its scope names the wording, so
    the old answer is never reused). Either way the CR goes through ``reopened`` with LOGIQ's run
    open; the caller queues ``understand``. Returns whether the text changed.

    Raises:
        NotAllowedError: ``person`` isn't the owner or an admin.
        RefusedError: the CR is archived; nothing was cancelled or failed and it isn't
            waiting on clarification; the same text after a failed run (that is
            Retry) or while waiting; or a changed text once ``edit_locked_at`` is set.
    """
    bundle = await load(session, cr)
    if not may_steer(bundle, person.id):
        msg = "Only the requirement owner or an admin edits the request"
        raise NotAllowedError(msg)
    if cr.archived_at is not None:
        raise RefusedError(ARCHIVED)
    run = run_of(bundle, person.id)
    changed = text != cr.text
    waiting = run.state == "idle" and waits_for_words(bundle)
    if run.state not in {"cancelled", "failed"} and not waiting:
        msg = "Only a cancelled or failed run, or a request waiting on answers, can be edited"
        raise RefusedError(msg)
    if not changed and run.state == "failed":
        msg = "LOGIQ's run failed: Retry runs it again"
        raise RefusedError(msg)
    if not changed and waiting:
        msg = "The request reads the same: change it, or reply instead"
        raise RefusedError(msg)
    if changed and run.edit_locked_at is not None:
        msg = (
            "Approvals have begun, so the request can't change: run it again as written"
        )
        raise RefusedError(msg)
    actor = as_person(person.id)
    verb = "Edited" if changed else "Run again"
    if changed:
        stale = [
            q.id
            for q in bundle.questions
            if q.status in ASKABLE or q.key == PREMISE_KEY
        ]
        for qid in stale:
            await questions.update_question(session, qid, status=SUPERSEDED)
            log.info("question.superseded", cr_id=cr.id, outcome="ok")
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(
                type="edited",
                actor=actor,
                reason=f"Edited by {person.display_name}",
                data={"from": cr.text, "to": text, "superseded": list(stale)},
            ),
        )
        cr = await crs.update_cr(session, cr.id, text=text, title=title_of(text))
    moved = await move(
        session,
        cr,
        "reopened",
        actor=actor,
        reason=f"{verb} by {person.display_name}",
    )
    await request_run(session, moved)
    return changed
