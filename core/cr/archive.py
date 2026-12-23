"""Archive and unarchive: the requester sets a change request aside,
and brings it back, at any time until it is finalized into a contract (``DONE``).

Archive is a reversible flag on the CR (``archived_at``, ``archived_by``), never a
status: ``withdrawn`` is terminal. While archived, a running stage is stopped first
(``cancel.stop``, and PROTOLAB's run aborted), no job starts, and every write (answers,
replies, approval, records, signatures) is refused; the signatures given stand. The
``archived`` event records what it stopped, so the stage can say so.

Unarchiving clears the flag and enqueues nothing itself. What the archive stopped waits
for the requester (LOGIQ's run reads cancelled, with Run again; PROTOLAB's didn't
finish, with Try again). Anything that was only queued (a CR ready to explore, a
simulation never run) picks up again through the worker's ``recover``, as after any
pause. Both run in the caller's transaction with the CR row locked; the route commits,
then ``stop_jobs``. App roles never count: only ``cr.owner_id`` may."""

from dataclasses import dataclass

from core.cr import loop, prototype
from core.cr.bundle import as_person, load
from core.cr.cancel import NotAllowedError, RefusedError, abort_jobs, stop
from core.cr.question_states import DONE
from core.cr.run_state import run_of
from core.db import Session
from core.db.cr_rows import CrRow, NewEvent
from core.db.repos import crs
from core.db.rows import Person


@dataclass(frozen=True)
class Archived:
    cr: CrRow
    stopped: str | None
    """The stage stopped on the way, or None when nothing was running."""


async def archive(session: Session, cr: CrRow, person: Person) -> Archived:
    """Stop a running stage (as a cancel does), then archive the CR.

    Raises:
        NotAllowedError: ``person`` isn't the requester.
        RefusedError: already archived, or finalized into a contract.
    """
    if person.id != cr.owner_id:
        msg = "Only the requester archives a request"
        raise NotAllowedError(msg)
    if cr.archived_at is not None:
        msg = "This request is already archived"
        raise RefusedError(msg)
    if cr.status in DONE:
        msg = "A request finalized into a contract can't be archived"
        raise RefusedError(msg)
    bundle = await load(session, cr)
    run = run_of(bundle, person.id)
    stopped = None
    if run.state == "running":
        cr, stopped = await stop(session, bundle, person, run.stage), run.stage
    sim = bundle.newest
    running = sim.id if sim is not None and sim.outcome is None else None
    event = await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="archived",
            actor=as_person(person.id),
            reason=f"Archived by {person.display_name}",
            data={"status": cr.status, "stopped": stopped, "simulation_id": running},
        ),
    )
    archived = await crs.update_cr(
        session, cr.id, archived_at=event.at, archived_by=person.id
    )
    return Archived(archived, stopped)


async def unarchive(session: Session, cr: CrRow, person: Person) -> CrRow:
    """Clear the flag; nothing is enqueued here (``recover`` picks up what was only
    queued). Sign-off resumes: a version every signer
    had already signed (or that waits on someone who left meanwhile) closes now, as
    ``loop.close_signing`` would have while it was archived.

    Raises:
        NotAllowedError: ``person`` isn't the requester.
        RefusedError: not archived.
    """
    if person.id != cr.owner_id:
        msg = "Only the requester unarchives a request"
        raise NotAllowedError(msg)
    if cr.archived_at is None:
        msg = "This request isn't archived"
        raise RefusedError(msg)
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="unarchived",
            actor=as_person(person.id),
            reason=f"Unarchived by {person.display_name}",
            data={"status": cr.status},
        ),
    )
    back = await crs.update_cr(session, cr.id, archived_at=None, archived_by=None)
    return await loop.close_signing(session, back)


async def stop_jobs(cr: CrRow) -> None:
    """After the archive commits: abort LOGIQ's stages and PROTOLAB's simulation,
    queued or running; each returns once its job has stopped."""
    await abort_jobs(cr.id)
    await prototype.abort(cr)
