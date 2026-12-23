"""PACTIQ's contract (ADR 0012 §4, §6, §8): built from the pinned simulation, signed by
its frozen signer departments and tagged people (ADR 0014 §4), finalised at close.
Each runs inside the caller's transaction, holding the CR's row lock; the caller
commits.

    check(session, cr, simulation)    -> list[str]    the dry run Approve calls first
    build(session, cr, simulation)    -> ContractRow  idempotent per fingerprint
    finalize(session, cr, contract)   -> ContractRow | None   the CR loop's close calls it
    run_checks(session, cr, contract) -> ContractRow  Run checks, from stored data

Signing is ``contract_sign``'s. Neither module imports ``core.cr.loop``: the loop's
close calls ``finalize``.
"""

from collections.abc import Collection

from pydantic import TypeAdapter

from core.agents.protolab.structure import Guess
from core.cr import conformance, coverage, held, ratify, rederive_checks, risk_record
from core.cr.bundle import PACTIQ, Bundle, load
from core.cr.contract_build import Built, assemble, contract_risk
from core.cr.contract_schemas import (
    Behaviour,
    ContractStatus,
    StoredConformance,
    TouchedSystem,
    Untouched,
)
from core.cr.snapshot import snapshot, systems
from core.db import ConflictError, Session
from core.db.cr_rows import (
    ContractRow,
    CrRow,
    NewEvent,
    SimulationRow,
)
from core.db.repos import contracts, crs, simulations
from core.logging import get_logger
from core.risk.rubric import Assessment, Phase

log = get_logger("core.cr")
_GUESSES = TypeAdapter(list[Guess])
_SYSTEMS = TypeAdapter(list[TouchedSystem])
SIGNING: ContractStatus = "in_sign_off"


class ContractError(ValueError):
    """The simulation can't be built into a contract: ``problems`` say why."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def _untouched(cr_systems: Collection[str], explored: list[str]) -> list[Untouched]:
    """Explored repos the simulation holds no logic of.

    Note: code systems only; planning models read and not used join when the
    simulation stores what it read."""
    return [
        Untouched(system=name, why="Exploration found none of the change's logic here")
        for name in explored
        if f"code:{name}" not in cr_systems
    ]


def _refusals(cr: CrRow, simulation: SimulationRow) -> list[str]:
    """A simulation of another CR or fingerprint, one not finished ``ok`` (§12.15 f:
    never a provisional view), one that didn't hold (``held``:
    too few runs passed, or none agreed), then the guess check's backstop (§5): a
    param PROTOLAB asked about is still open at this fingerprint (an answer moves it).
    One left assumed after the round is "assumed, not decided", never refused."""
    if simulation.cr_id != cr.id or simulation.fingerprint != cr.fingerprint:
        return [f"{simulation.id} isn't {cr.id}'s simulation at its fingerprint"]
    if simulation.outcome is None:  # running or evaluating (§12.15 f)
        return [f"{simulation.id} hasn't finished"]
    if simulation.outcome != "ok":
        return [f"{simulation.id} didn't finish: nothing to build from"]
    not_held = held.refusal(simulation)
    if not_held is not None:
        return [not_held]
    return [
        f"PROTOLAB asked {g.question or g.param}: it needs an answer first"
        for g in _GUESSES.validate_python(simulation.guessed)
        if g.status == "asked"
    ]


async def _assemble(
    session: Session, cr: CrRow, simulation: SimulationRow
) -> tuple[Bundle, Built]:
    bundle = await load(session, cr)
    row = snapshot(bundle.explorations)
    explored = [s.object for s in systems(row)] if row else []
    ran = conformance.pinned(simulation)
    ids: set[str] = (
        set() if isinstance(ran, str) else {s.id for s in ran.matrix.systems}
    )
    return bundle, assemble(simulation, bundle, _untouched(ids, explored))


def waiting_on(bundle: Bundle) -> list[str]:
    """Every rule the requester stated that its department hasn't approved yet: no
    contract is built while one waits (ADR 0010 §3 as amended), so
    everyone has approved before anyone is asked to sign."""
    return [
        f"{u.department.name if u.department else 'Its department'} hasn't approved"
        f" {u.label} yet: the contract is built once every rule you stated is approved"
        for u in ratify.unapproved(bundle)
    ]


async def check(session: Session, cr: CrRow, simulation: SimulationRow) -> list[str]:
    """Why ``simulation`` can't be approved and built, before anything is written:
    another CR's or fingerprint's simulation, one that didn't hold, an open guess, a
    stated rule its department hasn't approved (``waiting_on``), then any build
    problem.
    Empty when it can. Reads only; no sandbox and no model."""
    refused = _refusals(cr, simulation)
    if refused:
        return refused
    bundle, built = await _assemble(session, cr, simulation)
    return waiting_on(bundle) or built.problems


async def _rescore(
    session: Session, bundle: Bundle, row: ContractRow, risk: Assessment, phase: Phase
) -> None:
    """The contract's assessment kept at ``phase``: ``provisional`` at build,
    ``final`` at close (03 §2.3)."""
    pinned = risk.model_copy(update={"phase": phase})
    await risk_record.record(
        session, bundle.cr, row.fingerprint, pinned, previous=bundle.risk
    )


async def build(session: Session, cr: CrRow, simulation: SimulationRow) -> ContractRow:
    """The contract version for ``simulation``'s fingerprint: the one already built
    (not superseded) when there is one, so a second call writes nothing; else a new
    version ``in_sign_off``, a ``contract_built`` event and a provisional risk row,
    scored with the contract's systems touched. ``approval.approve`` freezes the
    signer set on the new version at the same score (``signoff.signer_set``).

    Raises:
        ContractError: another CR's or fingerprint's simulation, one that didn't
            hold, an open guess, a live
            version at another fingerprint (``settle`` supersedes it first), or a
            simulation that can't be built.
        ConflictError: another writer took the version and its row isn't readable.
    """
    refused = _refusals(cr, simulation)
    if refused:
        raise ContractError(refused)
    found = await contracts.at_fingerprint(session, cr.id, simulation.fingerprint)
    if found is not None:
        return found
    live = await contracts.current(session, cr.id)
    if live is not None:
        msg = f"v{live.version} is live at another fingerprint: supersede it first"
        raise ContractError([msg])
    bundle, built = await _assemble(session, cr, simulation)
    if built.new is None or built.risk is None:
        raise ContractError(built.problems)
    try:
        row = await contracts.create_version(session, cr.org_id, cr.id, built.new)
    except ConflictError:  # another writer built it first
        raced = await contracts.at_fingerprint(session, cr.id, simulation.fingerprint)
        if raced is None:
            raise
        return raced
    behaviour = Behaviour.model_validate(row.behaviour)
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="contract_built",
            actor=PACTIQ,
            reason=f"Built contract v{row.version}",
            data={
                "version": row.version,
                "fingerprint": row.fingerprint,
                "simulation_id": row.simulation_id,
            },
        ),
    )
    log.info(
        "contract.built",
        cr_id=cr.id,
        outcome="ok",
        attrs={
            "version": row.version,
            "outcomes": len(behaviour.outcomes),
            "excluded": len(behaviour.excluded),
            "drafts": len(row.drafts),
            "systems": len(row.systems),
        },
    )
    await _rescore(session, bundle, row, built.risk, "provisional")
    return row


async def _freeze(session: Session, cr: CrRow, row: ContractRow) -> ContractRow:
    """Conformance from the pinned simulation, stored on the version, and a
    ``conformance_run`` event. A system act 6 re-derived keeps its re-derived cells
    (``rederive_checks.overlay``); one a later contract replaced reads ``replaced``
    (ADR 0015 §6)."""
    simulation = await simulations.get(session, row.simulation_id)
    assert simulation is not None  # noqa: S101 - the foreign key holds it
    ran = conformance.pinned(simulation)
    if isinstance(ran, str):  # a contract is only built on a pinnable run
        raise ContractError([ran])
    fresh = conformance.cells(Behaviour.model_validate(row.behaviour), ran)
    before = (
        StoredConformance.model_validate(row.conformance) if row.conformance else None
    )
    closed = await contracts.closed(session, cr.project_id)
    gone = coverage.replaced_by(closed, cr.id, row.version)
    result = conformance.replaced(rederive_checks.overlay(fresh, before), gone)
    stored = await contracts.set_conformance(
        session,
        cr.id,
        row.version,
        result.model_dump(mode="json"),
    )
    counts = rederive_checks.counts(result)
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="conformance_run",
            actor=PACTIQ,
            reason=f"Checked v{row.version}: {counts['pass']} pass, {counts['fail']} fail",
            data={"version": row.version, **counts},
        ),
    )
    log.info("contract.conformance", cr_id=cr.id, outcome="ok", attrs=counts)
    return stored


async def finalize(
    session: Session, cr: CrRow, contract: ContractRow
) -> ContractRow | None:
    """The close (§8.3), after every signer signed: the version marked signed, the
    ``final`` risk row, and conformance frozen. None when it was no longer in
    sign-off (signed already or superseded), so a second close changes nothing. No
    model and no sandbox run here."""
    signed = await contracts.mark_signed(session, cr.id, contract.version)
    if signed is None:
        return None
    bundle = await load(session, cr)
    risk = contract_risk(bundle, len(_SYSTEMS.validate_python(signed.systems)))
    await _rescore(session, bundle, signed, risk, "final")
    return await _freeze(session, cr, signed)


async def run_checks(session: Session, cr: CrRow, contract: ContractRow) -> ContractRow:
    """Run checks from stored data: conformance again from the pinned simulation,
    each system act 6 re-derived keeping its re-derived cells. A newer indexed commit
    is ``core.cr.rederive``'s, queued by the route instead."""
    return await _freeze(session, cr, contract)
