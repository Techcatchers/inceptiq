"""The requirement owner's approval of the behaviour (ADR 0012 §8.2): every refusal
before any write, then the ``behaviour_approved`` event, PACTIQ's contract and the move
to ``awaiting_approvals``. It imports both the loop and the contract, so the contract
never imports the loop (§8.3). Runs in the caller's transaction; the caller commits.

A seeded project's engine path (CR-1042) approves the engine's behaviour, pinned to its
fingerprint as before, and builds its contract the same way: from
PROTOLAB's newest ``ok`` simulation at that fingerprint, so its Contract step is never
skipped. Until PROTOLAB has one, Approve is 409, as on any CR. That path is retired
since LOGIQ 0.10.0: an answer sets no engine rule, so a seeded CR's behaviour stays
unpriced and Approve says so (``RETIRED``)."""

import uuid

from pydantic import JsonValue

from core.cr import contract, coverage, held, loop, signoff, sim_phase, simulate
from core.cr.answers import Refused
from core.cr.bundle import ARCHIVED, Bundle, as_person, load
from core.cr.contract_build import contract_risk
from core.cr.question_states import DONE
from core.cr.tab_schemas import BehaviourOut, SimulatedBehaviourOut
from core.db import Session
from core.db.cr_rows import ContractRow, CrRow, NewEvent, SimulationRow
from core.db.repos import contracts, crs
from core.lifecycle.machine import TERMINAL

type Approvable = BehaviourOut | SimulatedBehaviourOut
NO_RESULTS = "PROTOLAB has no results to build the contract from"
RETIRED = (
    "This project's examples aren't priced any more; approve from PROTOLAB's simulation"
)
"""The seeded engine path is retired (LOGIQ 0.10.0): an answer sets no engine rule, so a
seeded CR's behaviour stays unpriced and only a simulation's figures can be approved."""
ENDED_EMPTY = frozenset({"no_logic", "error", "schema_invalid"})
"""A seeded CR's newest simulation ended with nothing to build a contract from."""
APPROVABLE = frozenset({"in_business_review", "awaiting_approvals"}) | (DONE - TERMINAL)
"""Where a simulation's approval is taken: first in business review, then again (a
no-op) once its contract is in sign-off or signed; never on a closed CR."""


def _pinned(found: Approvable, fingerprint: str, simulation_id: str | None) -> None:
    """The behaviour the owner saw is the current one: the fingerprint, and on a CR with
    no examples the simulation too.

    Raises:
        Refused: 409 an engine figure is missing (``RETIRED``), no simulation was
            named, or the fingerprint or simulation has moved on.
    """
    if isinstance(found, BehaviourOut) and found.unpriced:
        raise Refused(409, RETIRED)
    seen = simulation_id if isinstance(found, SimulatedBehaviourOut) else None
    pinned = found.simulation_id if isinstance(found, SimulatedBehaviourOut) else None
    if pinned and seen is None:
        raise Refused(409, "Review the current simulation, then approve")
    if fingerprint != found.fingerprint or seen != pinned:
        raise Refused(409, "The behaviour changed: review it again")


class StaleSnapshot(Refused):
    """A contract closed since this CR simulated (ADR 0015 §3): the API answers 409
    with the problem type ``stale_snapshot``, so the web keys on the type, not the
    words."""

    def __init__(self, detail: str) -> None:
        super().__init__(409, detail)


class SimulationNotHeld(Refused):
    """The current simulation didn't hold (CR-1061, ``held``): too few runs passed, or
    none agreed. The API answers 409 with the problem type ``simulation_not_held`` and
    ``held.refusal``'s words."""

    def __init__(self, detail: str) -> None:
        super().__init__(409, detail)


EVALUATING = "PROTOLAB is still evaluating which run to pick"
SIMULATING = "PROTOLAB is still simulating"


def still_open(row: SimulationRow | None) -> str:
    """Approve's 409 while a simulation on the request is open (§12.15 f)."""
    evaluating = row is not None and sim_phase.phase(row) == "evaluating"
    return EVALUATING if evaluating else SIMULATING


def _offered(bundle: Bundle) -> Approvable:
    """What the owner was offered to approve.

    Raises:
        SimulationNotHeld: 409, the current simulation didn't hold (``simulate.unheld``
            offers nothing from it).
        Refused: 409 while a simulation of the request is open (§12.15 f), "PROTOLAB
            is still evaluating which run to pick" once both runs are in, else
            "PROTOLAB is still simulating"; 409 still simulating with no ``ok`` run
            yet; 404 a blocking decision is open.
    """
    if simulate.is_open(bundle):  # any open row, first (§12.15 f)
        raise Refused(409, still_open(bundle.open or bundle.newest))
    if (sim := bundle.simulation) is not None and (why := held.refusal(sim)):
        raise SimulationNotHeld(why)
    found = simulate.approvable(bundle)
    if found is None and simulate.simulating(bundle):
        raise Refused(409, SIMULATING)
    if found is None:
        raise Refused(404, "Not every blocking decision is in")
    return found


async def _checked(session: Session, bundle: Bundle, simulation: SimulationRow) -> None:
    """The last refusals, before any write: the CR outside business review and
    sign-off, a contract closed since it simulated (ADR 0015 §3), then whatever
    ``contract.check`` finds.

    Raises:
        Refused: 409 with the reason, or the contract's problems.
        StaleSnapshot: 409, Run again first.
    """
    cr = bundle.cr
    if cr.status not in APPROVABLE:
        raise Refused(409, f"{cr.id} is {cr.status}: approve it in business review")
    if held := coverage.stale(bundle, simulation):
        raise StaleSnapshot(coverage.stale_text(held))
    problems = await contract.check(session, cr, simulation)
    if problems:
        raise Refused(409, "; ".join(problems))


async def _event(
    session: Session, cr: CrRow, person_id: uuid.UUID, data: dict[str, JsonValue]
) -> None:
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="behaviour_approved",
            actor=as_person(person_id),
            reason="Approved the behaviour",
            data=data,
        ),
    )


async def _freeze(session: Session, cr: CrRow, built: ContractRow) -> None:
    """Freeze a new version's signer set at the risk it was built at (ADR 0014 §4),
    with the signers of a baseline it changes (ADR 0015 §5)."""
    bundle = await load(session, cr)
    risk = contract_risk(bundle, len(built.systems))
    found = signoff.signer_set(bundle, risk, coverage.stored(built.inherits))
    await contracts.freeze_signers(
        session,
        cr.id,
        built.version,
        departments=found.departments,
        people=found.people,
        approved_alone_level=risk.level if found.approved_alone else None,
        unmatched_floors=found.unmatched_floors,
    )


async def approve(
    session: Session,
    cr_id: str,
    person_id: uuid.UUID,
    fingerprint: str,
    simulation_id: str | None,
) -> CrRow:
    """Approve the behaviour pinned to ``fingerprint`` (and ``simulation_id`` on a CR
    with no examples). In order: lock the CR; refuse anyone but the owner, an archived
    CR, a simulation that didn't hold, a behaviour not ready, a stale pin, no ``ok`` simulation to build from (the
    seeded path), then anything ``contract.check`` finds (an asked guess included);
    write the event once per fingerprint and simulation; build the contract
    (idempotent per fingerprint); move ``in_business_review → awaiting_approvals``;
    then ``loop.close_signing``, which closes a contract that needs no signature.
    A second call writes nothing. Returns the locked CR, as it now stands.

    Raises:
        Refused: 403 not the owner; 404 a blocking decision is open; 409 the CR is
            archived, PROTOLAB is still simulating or (seeded) has no results to build
            from, a stale pin, a stale snapshot (``StaleSnapshot``), a simulation
            that didn't hold (``SimulationNotHeld``), an unpriced decision, a CR
            outside business review and sign-off, or the contract's problems.
        TransitionError: the CR can't move to ``awaiting_approvals`` (409).
    """
    cr = await crs.get_cr(session, cr_id, for_update=True)
    assert cr is not None  # noqa: S101 - the route's CurrentCr just loaded it
    if person_id != cr.owner_id:
        raise Refused(403, "Only the requirement owner approves")
    if cr.archived_at is not None:
        raise Refused(409, ARCHIVED)
    bundle = await load(session, cr)
    found = _offered(bundle)
    _pinned(found, fingerprint, simulation_id)
    sim = bundle.simulation  # the contract's source, on the seeded path too
    if sim is None:  # seeded: the engine's behaviour is shown before PROTOLAB's run
        last = bundle.newest.outcome if bundle.newest else None
        raise Refused(409, NO_RESULTS if last in ENDED_EMPTY else SIMULATING)
    await _checked(session, bundle, sim)
    if found.approval is None:
        data: dict[str, JsonValue] = {
            "fingerprint": fingerprint,
            "simulation_id": sim.id,
        }
        await _event(session, cr, person_id, data)
    fresh = await contracts.at_fingerprint(session, cr.id, sim.fingerprint) is None
    try:
        built = await contract.build(session, cr, sim)
    except contract.ContractError as refused:  # a version live at another fingerprint
        raise Refused(409, str(refused)) from None  # the caller rolls the event back
    if fresh:  # frozen once, with the version: a second approve changes nothing
        await _freeze(session, cr, built)
    if cr.status == "in_business_review":
        cr = await loop.move(
            session, cr, "awaiting_approvals", actor=as_person(person_id)
        )
    # A contract with no signer role closes now, unless a stated rule waits (§8.3).
    return await loop.close_signing(session, cr)
