"""PROTOLAB's simulation and PACTIQ's contract (ADR 0012 §9). Reads are open to any
signed-in user, as is Try your own (it stores nothing); the gate makes every other
write editor or above, and Run again is the owner's or an admin's.

Run again queues PROTOLAB's simulate job. Signing records the signature, then asks the
CR loop to close (``loop.close_signing``). Run checks queues act 6's re-derivation when
the index holds a newer commit (``core.cr.rederive``).
"""

from fastapi import APIRouter, HTTPException, Response

from core.api.auth.deps import CurrentAuth, is_admin
from core.api.deps import CurrentCr, CurrentPerson, DbSession, RequestTrace
from core.api.problems import INVALID, documented
from core.cr import (
    contract,
    contract_sign,
    contract_view,
    flow_links,
    keep,
    loop,
    pick_view,
    prototype,
    ratify,
    rederive,
    signed_view,
    sim_phase,
    sim_view,
)
from core.cr.answers import Refused
from core.cr.bundle import ARCHIVED, as_person, load
from core.cr.contract_schemas import ContractOut, CrSimulationOut, Rederiving, SignIn
from core.cr.question_states import DONE
from core.cr.run_state import may_steer
from core.cr.schemas import Accepted
from core.cr.sim_schemas import KeepIn, KeptOut, TryIn, TryOut
from core.cr.views import status_of
from core.db import Session
from core.db.cr_rows import CrRow
from core.db.repos import contracts, crs, simulations
from core.db.rows import Person

router = APIRouter(prefix="/api", tags=["contract"], responses=INVALID)
SHOWS_LAST_OK = frozenset({None, "schema_invalid", "error"})
"""Outcomes Simulate shows the last ``ok`` run beside: running (None) or failed."""


@router.get(
    "/crs/{cr_id}/simulation",
    operation_id="get_cr_simulation",
    responses=documented(404),
)
async def get_cr_simulation(
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    caller: CurrentAuth,
    simulation_id: str | None = None,
) -> CrSimulationOut:
    """The CR's newest simulation at its current fingerprint, running, ok or failed;
    404 until PROTOLAB has started one. With ``simulation_id``, that simulation (the
    one a contract pins, even after newer ones), or 404 unless it is this CR's. One
    running or failed names the newest ``ok`` one at its fingerprint (``last_ok_id``);
    only an admin gets the frame's ``refusals``."""
    if simulation_id is None:
        fingerprint = await prototype.fingerprint_of(session, cr)
        found = await simulations.latest(session, cr.id, fingerprint)
    else:
        found = await simulations.get(session, simulation_id)
        found = found if found is not None and found.cr_id == cr.id else None
    if found is None:
        raise HTTPException(status_code=404, detail="No simulation yet")
    bundle = await load(session, cr)
    names = {p.id: p.display_name for p in bundle.people.values()}
    # ADR 0015 §3: Run again in sign-off too, while a contract closed since it ran.
    stale = cr.status == "awaiting_approvals" and bool(signed_view.stale(bundle))
    steer = may_steer(bundle, person.id) and (cr.status in prototype.SIMULATES or stale)
    last_ok = (  # what Simulate shows beside a run in progress or failed
        await simulations.latest(session, cr.id, found.fingerprint, ok_only=True)
        if found.outcome in SHOWS_LAST_OK
        else None
    )
    return sim_view.simulation_out(
        found,
        names,
        can_rerun=steer,
        last_ok_id=last_ok.id if last_ok else None,
        admin=is_admin(caller),
        questions=bundle.questions,
        departments={d.id: d.name for d in bundle.departments.values()},
        links=await flow_links.fallback(
            session, cr.project_id, sim_phase.as_shown(found)
        ),
        answered_by=pick_view.answered(bundle),
    )


@router.post(
    "/crs/{cr_id}/simulation",
    operation_id="rerun_simulation",
    status_code=202,
    responses=documented(403, 404, 409),
)
async def rerun_simulation(
    cr: CurrentCr, person: CurrentPerson, session: DbSession, trace: RequestTrace
) -> Accepted:
    """Run PROTOLAB again at the same fingerprint: a new simulation row. The owner or
    an admin, as Run again (ADR 0008 §6); 403 for anyone else; 409 unless the CR is in
    business review, or in sign-off with a stale snapshot (ADR 0015 §3: a contract
    closed since it ran), where it supersedes the version in sign-off and goes back to
    business review first. A run already queued or running at this fingerprint is the
    one that answers. It never moves the fingerprint, nor touches a contract built for
    it. 409 while the CR is archived."""
    if cr.archived_at is not None:
        raise HTTPException(status_code=409, detail=ARCHIVED)
    if not may_steer(await load(session, cr), person.id):
        raise HTTPException(
            status_code=403,
            detail="Only the requirement owner or an admin runs PROTOLAB again",
        )
    if cr.status == "awaiting_approvals":
        locked = await crs.get_cr(session, cr.id, for_update=True)
        assert locked is not None  # noqa: S101 - CurrentCr just loaded it
        if locked.archived_at is not None:  # archived since the check above
            raise HTTPException(status_code=409, detail=ARCHIVED)
        cr = await loop.rerun_stale(session, locked, actor=as_person(person.id))
        await session.commit()  # the worker reads business review before it runs
    queued = await prototype.rerun(
        session, cr, request_id=trace.request_id, traceparent=trace.traceparent
    )
    if queued == "not_now":
        raise HTTPException(
            status_code=409, detail="PROTOLAB simulates a request in business review"
        )
    return Accepted(id=cr.id, status=status_of(cr))


@router.post(
    "/crs/{cr_id}/simulation/try",
    operation_id="try_record",
    responses=documented(409, 422, 503, 504),
)
async def try_record(body: TryIn, cr: CurrentCr, session: DbSession) -> TryOut:
    """Try your own: every run's as-is and to-be code on ``record`` in the sandbox, on
    the worker (the api never reaches the sandbox), one cell per system with its
    agreement and traces. Any signed-in user; no model call; nothing stored. 409 until
    the CR's current simulation is ``ok``; 422 when the record doesn't fit its
    ``record_schema``; 503 when the queue or the sandbox is down; 504 past 20 s; 409
    while the CR is archived."""
    if cr.archived_at is not None:
        raise HTTPException(status_code=409, detail=ARCHIVED)
    simulation = await keep.current(session, cr)
    if simulation is None:
        raise HTTPException(status_code=409, detail="PROTOLAB hasn't simulated it yet")
    try:
        keep.check_record(simulation, body.record)
    except Refused as refused:
        raise HTTPException(refused.status, refused.detail) from None
    await session.rollback()  # no transaction is held while the worker runs it
    try:
        found = await prototype.try_on_worker(simulation.id, body.record)
    except prototype.TryTimeoutError:
        raise HTTPException(504, "Try took too long") from None
    except prototype.SandboxDownError:
        raise HTTPException(503, "The sandbox isn't answering: try again") from None
    return TryOut(simulation_id=simulation.id, cells=pick_view.api_cells(found))


async def _settled(session: Session, cr: CrRow, trace: RequestTrace) -> None:
    """After a keep or a remove's commit: PROTOLAB re-runs on the new record set."""
    await session.commit()
    await prototype.enqueue_if_needed(
        cr, request_id=trace.request_id, traceparent=trace.traceparent
    )


@router.post(
    "/crs/{cr_id}/simulation/records",
    operation_id="keep_record",
    status_code=202,
    responses=documented(404, 409, 422),
)
async def keep_record(
    body: KeepIn,
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> KeptOut:
    """Keep a record from Try your own as one of the CR's scenarios: any editor, in
    business review or awaiting approvals. It moves the fingerprint, so a contract in
    sign-off is superseded and its signers sign again; PROTOLAB re-runs the code on
    the new record set with no model call. Keeping one already kept is a no-op. 409
    for the state, a signed contract, a ``simulation_id`` that isn't current or the
    cap of 10, and while the CR is archived; 422 when the record doesn't fit the
    schema, or when it is a row read from the connected database (a kept record
    reaches a model; rows never do)."""
    try:
        settled, example_id = await keep.keep(
            session,
            cr,
            person.id,
            record=body.record,
            kind=body.kind,
            title=body.title,
            simulation_id=body.simulation_id,
        )
    except Refused as refused:
        await session.rollback()
        raise HTTPException(refused.status, refused.detail) from None
    await _settled(session, settled, trace)
    return KeptOut(id=example_id)


@router.delete(
    "/crs/{cr_id}/simulation/records/{example_id}",
    operation_id="remove_record",
    status_code=202,
    responses=documented(404, 409),
)
async def remove_record(
    example_id: str,
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> KeptOut:
    """Remove a kept record (G6): any editor, with Keep's states and 409s; 404 when
    the CR keeps no such record. It moves the fingerprint as a keep does."""
    try:
        settled = await keep.remove(session, cr, person.id, example_id)
    except Refused as refused:
        await session.rollback()
        raise HTTPException(refused.status, refused.detail) from None
    await _settled(session, settled, trace)
    return KeptOut(id=example_id)


async def _view(
    session: Session,
    cr: CrRow,
    person: Person,
    rederiving: list[Rederiving] | None = None,
) -> ContractOut:
    """The current version as the caller reads it. ``rederiving`` as known (Run
    checks just queued them); else read from the queue."""
    bundle = await load(session, cr)
    row = bundle.contract
    assert row is not None  # noqa: S101 - every caller just read or wrote it
    if rederiving is None:
        rederiving = await rederive.rederiving(row)
    pinned = await simulations.get(session, row.simulation_id)
    assert pinned is not None  # noqa: S101 - the foreign key holds it
    return contract_view.contract_out(
        pinned,
        await contracts.list_versions(session, cr.id),
        bundle,
        unapproved=ratify.unapproved(bundle),
        caller=person.id,
        rederiving=rederiving,
        links=await flow_links.fallback(session, cr.project_id, pinned),
    )


@router.get(
    "/crs/{cr_id}/contract", operation_id="get_contract", responses=documented(404)
)
async def get_contract(
    cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> ContractOut:
    """The current contract version (not superseded); 404 until one is built. Its
    fingerprint may lag ``cr.fingerprint``: a changed decision moves the CR's at once,
    and the contract is superseded only when ``settle`` runs. ``waiting_on`` and
    ``can_sign`` are read for the caller; ``conformance.rederiving`` lists the systems
    act 6 is re-deriving (poll while it isn't empty)."""
    found = await contracts.current(session, cr.id)
    if found is None:
        raise HTTPException(status_code=404, detail="No contract yet")
    return await _view(session, cr, person)


@router.post(
    "/crs/{cr_id}/contract/signatures",
    operation_id="sign_contract",
    responses=documented(403, 404, 409),
)
async def sign_contract(
    body: SignIn, cr: CurrentCr, person: CurrentPerson, session: DbSession
) -> ContractOut:
    """Sign ``version`` at ``fingerprint`` for ``departments``, and as the caller when
    the requester tagged them (one ``contract_signed`` event, ``data: {version,
    fingerprint, departments, as_person, via}``, by ``person:<id>``): 409 when the
    version or fingerprint isn't current or it isn't in sign-off, and while the CR is
    archived ("This request is archived"; the signatures given stand); 403 when a listed
    department isn't the caller's to sign (a sign-off person of it in the project, or
    an assignee of one of its questions on this CR) or has signed, or when nothing is
    theirs to sign. Then the CR loop closes sign-off once every signer has."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    try:
        await contract_sign.sign(session, locked, person.id, body)
    except LookupError:
        raise HTTPException(status_code=404, detail="No contract yet") from None
    except contract_sign.StaleContractError as stale:
        raise HTTPException(status_code=409, detail=str(stale)) from None
    except contract_sign.NotSignerError as refused:
        raise HTTPException(status_code=403, detail=str(refused)) from None
    await loop.close_signing(session, locked)
    await session.commit()
    return await _view(session, locked, person)


@router.post(
    "/crs/{cr_id}/contract/conformance",
    operation_id="run_conformance",
    responses={
        202: {"model": ContractOut, "description": "Re-deriving at a newer commit"},
        **documented(404, 409, 503),
    },
)
async def run_conformance(
    cr: CurrentCr,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
    response: Response,
) -> ContractOut:
    """Run checks. When the index holds a contract system at a newer commit (or
    revision) than the one last read, act 6 re-derives those systems on the worker:
    202 with the contract as it stands, ``conformance.rederiving`` naming them, and
    the page polls ``get_contract`` until it's empty. Otherwise conformance again
    from stored data, stored on the signed version: 200, synchronously. Editors and
    above (the gate); 409 before the CR is approved for development; 503 when the
    worker queue can't take the re-derivation."""
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - CurrentCr just loaded it
    found = await contracts.current(session, cr.id)
    if found is None:
        raise HTTPException(status_code=404, detail="No contract yet")
    if locked.status not in DONE or found.status != "signed":
        raise HTTPException(
            status_code=409, detail="Checks run once the contract is signed"
        )
    stale = await rederive.stale(session, locked, found)
    try:
        for system, commit in stale.items():
            await rederive.enqueue(
                cr.id,
                system,
                commit,
                request_id=trace.request_id,
                traceparent=trace.traceparent,
            )
    except Exception:  # noqa: BLE001 - any queue failure is the one 503
        await session.rollback()
        raise HTTPException(
            503, "The worker queue isn't answering: try again"
        ) from None
    busy = await rederive.rederiving(found) or [
        Rederiving(system=s, commit=c) for s, c in stale.items()
    ]
    if busy:  # a job queued now, or one still syncing or deriving
        response.status_code = 202
        await session.rollback()  # nothing written: the lock goes before the read
        return await _view(session, locked, person, busy)
    await contract.run_checks(session, locked, found)
    await session.commit()
    return await _view(session, locked, person, [])
