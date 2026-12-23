"""Act 6's re-derivation (ADR 0012 §6, §8.5), a queue job keyed
``rederive:<cr>:<system>``, one at a time per system, the commit an argument: Run
checks enqueues it for each contract system whose resource the index holds at a newer
commit (or revision) than the one last read.

1. **Sync** the system's resource through the existing sync job and wait for it
   (``rederive_read``).
2. **Read** the same cited symbols or line items at the new commit, and the planning
   structure that exists now. Gone: the cells read ``not_run`` (``refs_gone``).
   Byte for byte the ones pinned: the pinned cells stand, with no model call.
3. **Derive** k as-is runs of that system (2 ``workhorse``, 1 ``crosscheck``) on the
   contract's pinned frame, PROTOLAB's Logic with every check on the as-is half
   (cites at the new commit, the AST, figures, the trace); a proposed line item that
   now exists and matches is no longer proposed. The to-be stays the contract's: the
   runs vote on the as-is alone. With ``agent.TWO_RUNS``, two runs (``rederive_two``).
4. **Run** them in the sandbox on the contract's records (rows never reach a model).
5. **Recompute** that system's cells with conformance and store them on the version,
   with ``rederived: [{system, commit, code_hashes, at}]`` and a ``conformance_run``
   event; the runs' ledger rows go first, in their own transaction. A system whose
   last re-derivation is that commit is left alone.

Every figure is a sandbox result (rule 3); refused logic is recorded, and its cells
read ``not_run`` (``refused``). Logs carry counts only, never code, records or text.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from core import queue, tracing
from core.agents.protolab import agent, cells
from core.agents.protolab.accept import reads
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Frame, Matrix, Run, SystemRef
from core.blobs import BlobError
from core.cr import (
    conformance,
    coverage,
    prototype,
    rederive_checks,
    rederive_read,
    rederive_spend,
    rederive_two,
)
from core.cr.bundle import PACTIQ
from core.cr.conformance import Pinned
from core.cr.contract_schemas import (
    Behaviour,
    ConformanceCell,
    Rederivation,
    Rederiving,
    StoredConformance,
    TouchedSystem,
)
from core.cr.prototype.pipeline import derive_runs
from core.db import Session, session_scope
from core.db.cr_rows import ContractRow, CrRow, NewEvent
from core.db.repos import connections, contracts, crs, simulations
from core.db.rows import ConnectionRow
from core.index_store import IndexMissing
from core.logging import bound, get_logger

HEARTBEAT_S = 60
TIMEOUT_S = rederive_read.WAIT_S + prototype.TIMEOUT_S
"""The sync's wait, then the k runs (generous: PROTOLAB's whole run, frame included)."""
SIGNED = "signed"
log = get_logger("core.cr.rederive")


def key(cr_id: str, system: str) -> str:
    """One job per system at a time, so an older commit never lands after a newer."""
    return f"rederive:{cr_id}:{system}"


def stored(row: ContractRow) -> StoredConformance | None:
    return (
        StoredConformance.model_validate(row.conformance) if row.conformance else None
    )


async def stale(session: Session, cr: CrRow, row: ContractRow) -> dict[str, str]:
    """The signed contract's systems whose resource the index holds at a newer commit
    than the one last read, each with that commit; empty before signing. A system a
    later contract replaced is skipped: that contract checks it (ADR 0015 §6)."""
    if row.status != SIGNED:
        return {}
    simulation = await simulations.get(session, row.simulation_id)
    ran = conformance.pinned(simulation) if simulation else "missing"
    if isinstance(ran, str):
        return {}
    read = rederive_checks.last_read(ran.matrix.systems, stored(row))
    syncs = await connections.project_sync_state(session, cr.project_id)
    closed = await contracts.closed(session, cr.project_id)
    gone = coverage.replaced_by(closed, cr.id, row.version)
    return {
        s: c for s, c in rederive_checks.newer(read, syncs).items() if s not in gone
    }


async def rederiving(row: ContractRow) -> list[Rederiving]:
    """The signed contract's code and planning systems whose job is queued or running
    now, each with the commit the job reads, whatever the sync says meanwhile. The
    queue unreachable reads as none, with a warning: the page shows what's stored and
    stops polling."""
    if row.status != SIGNED:
        return []
    systems = [
        s.id
        for s in (TouchedSystem.model_validate(x) for x in row.systems)
        if s.kind in rederive_checks.READS
    ]
    found: list[Rederiving] = []
    try:
        for system in systems:
            args = await queue.pending_args(key(row.cr_id, system))
            if args is not None:
                found.append(Rederiving(system=system, commit=str(args.get("commit"))))
    except Exception as error:  # noqa: BLE001 - a read must never 500 on the queue
        log.warning(
            "queue.pending_failed",
            cr_id=row.cr_id,
            outcome="error",
            error={"kind": type(error).__name__},
        )
        return []
    return found


async def enqueue(
    cr_id: str,
    system: str,
    commit: str,
    *,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> bool:
    """Queue the re-derivation at ``commit``; false when the system's is already
    queued or running (the next Run checks queues a newer commit after it)."""
    return await queue.enqueue(
        rederive,
        key=key(cr_id, system),
        timeout_s=TIMEOUT_S,
        heartbeat_s=HEARTBEAT_S,
        cr_id=cr_id,
        system=system,
        commit=commit,
        request_id=request_id,
        traceparent=traceparent,
    )


@dataclass(frozen=True)
class _Start:
    cr: CrRow
    version: int
    behaviour: Behaviour
    pinned: Pinned
    old: SystemRef
    connection: ConnectionRow
    read_at: str
    """The commit last read for the system: a sync that lands there has no news."""


async def _start(cr_id: str, system: str, commit: str) -> _Start | str:
    """What the job reads first, or why it has nothing to do."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        row = await contracts.current(session, cr_id) if cr else None
        if cr is None or row is None or row.status != SIGNED:
            return "not_signed"
        if rederive_checks.last(stored(row), system) == commit:
            return "done"
        simulation = await simulations.get(session, row.simulation_id)
        ran = conformance.pinned(simulation) if simulation else "missing"
        if isinstance(ran, str):
            return "no_pin"
        old = next((s for s in ran.matrix.systems if s.id == system), None)
        if old is None:
            return "no_system"
        target = await rederive_read.target(session, cr.project_id, system)
        if target is None:
            return "no_connection"
    behaviour = Behaviour.model_validate(row.behaviour)
    read_at = rederive_checks.last_read([old], stored(row)).get(system, old.commit)
    return _Start(cr, row.version, behaviour, ran, old, target, read_at)


def _cells(
    s: _Start,
    frame: Frame,
    diffs: dict[str, list[str]],
    runs: list[Run],
    chosen: int | Pick | None,
) -> list[ConformanceCell] | None:
    """That system's cells from the runs (each voting on the as-is alone against the
    contract's to-be) and the one ``chosen``: k = 3's canonical index, or two runs'
    pick (``rederive_two``); None when no run returned a cell and a provider failed
    (store nothing: the next Run checks tries again)."""
    if chosen is None:
        if any(f.kind == "provider_error" for r in runs for f in r.failures):
            return None
        return rederive_checks.unrun(s.behaviour, frame, s.old.id, "refused")
    pinned = s.pinned.logic(s.old.id)
    waits: dict[str, list[str]] = {}
    if pinned is not None:
        waits = {s.old.id: sorted(reads(pinned.to_be.code, frame))}
        runs = rederive_checks.with_pinned_to_be(runs, s.old.id, pinned)
    if isinstance(chosen, Pick):
        index = chosen.run
        shown = rederive_two.shown(runs, chosen, frame.outputs, waits)
    else:
        index, shown = chosen, cells.cells(runs, {s.old.id: chosen}, waits)
    p = Pinned(
        frame=frame,
        matrix=Matrix(systems=[s.old], cells=shown),
        runs=runs,
        picks={s.old.id: index},
        records=s.pinned.records,
    )
    traces = {
        c.scenario: c.trace for c in s.pinned.matrix.cells if c.system == s.old.id
    }
    found = rederive_checks.pinned_traces(
        conformance.cells(s.behaviour, p).cells, traces
    )
    return rederive_checks.with_diffs(found, diffs, frame)


async def _finish(
    s: _Start, sha: str, found: Sequence[ConformanceCell], hashes: list[str]
) -> dict[str, int] | None:
    """Store the cells and the re-derivation on the version, under the CR's lock;
    None when the version moved on or the system's last re-derivation is ``sha``."""
    async with session_scope() as session:
        await crs.get_cr(session, s.cr.id, for_update=True)  # beside Run checks
        row = await contracts.current(session, s.cr.id)
        if row is None or (row.version, row.status) != (s.version, SIGNED):
            return None
        held = stored(row) or conformance.cells(s.behaviour, s.pinned)
        if rederive_checks.last(held, s.old.id) == sha:
            return None
        entry = Rederivation(
            system=s.old.id, commit=sha, code_hashes=hashes, at=datetime.now(UTC)
        )
        new = StoredConformance(
            cells=rederive_checks.replaced(held, s.old.id, found),
            rederived=[*held.rederived, entry],
        )
        await contracts.set_conformance(
            session, s.cr.id, row.version, new.model_dump(mode="json")
        )
        counts = rederive_checks.counts(new, s.old.id)
        await crs.add_event(
            session,
            s.cr.org_id,
            s.cr.id,
            NewEvent(
                type="conformance_run",
                actor=PACTIQ,
                reason=(
                    f"Re-derived {s.old.label} at {sha[:12]}: "
                    f"{counts['pass']} pass, {counts['fail']} fail"
                ),
                data={
                    "version": row.version,
                    "system": s.old.id,
                    "commit": sha,
                    **counts,
                },
            ),
        )
    return counts


def _stored(
    outcome: str, counts: dict[str, int] | None
) -> tuple[str, dict[str, object]]:
    return (outcome, dict(counts)) if counts is not None else ("moved_on", {})


async def _read(s: _Start, sha: str) -> rederive_read.Read | str:
    """The system at ``sha``, or the error kind when its code index can't be fetched
    (ADR 0018 §4)."""
    try:
        return await rederive_read.read(s.cr.project_id, s.connection, s.old, sha)
    except IndexMissing:
        return "index_missing"
    except BlobError:
        return "index_unavailable"


async def _derive(s: _Start, sha: str, trace: str) -> tuple[str, dict[str, object]]:
    """Steps 2 to 5 at ``sha``; the outcome and the log's counts."""
    read = await _read(s, sha)
    if isinstance(read, str):
        return read, {}
    if not read.system.pieces:  # the cited symbols are gone: an end state
        gone = rederive_checks.unrun(s.behaviour, s.pinned.frame, s.old.id, "refs_gone")
        return _stored("refs_gone", await _finish(s, sha, gone, []))
    frame, diffs = rederive_checks.settle_structure(s.pinned.frame, read.existing)
    if (
        frame is s.pinned.frame
        and not diffs
        and rederive_checks.identical(s.old, read.system.pieces)
    ):
        same = conformance.cells(s.behaviour, s.pinned).cells
        hashes = [
            rl.code_hash
            for r in s.pinned.runs
            for rl in r.logic
            if rl.logic.system == s.old.id
        ]
        return _stored("identical", await _finish(s, sha, same, hashes))
    inputs = await rederive_read.inputs(s.cr, read.system)
    specs = agent.TWO_LOGIC if agent.TWO_RUNS else agent.LOGIC
    derived, lost = await derive_runs(inputs, frame, prototype.sandbox(), trace, specs)
    # the runs that finished: spent whatever follows
    await rederive_spend.record(s.cr, rederive_spend.of_runs(derived))
    attrs = rederive_spend.attrs(derived)
    if lost:
        return "sandbox_unavailable", attrs
    expected = {o.scenario: o.outputs for o in s.behaviour.outcomes}
    runs = rederive_checks.as_is_votes([d.run for d in derived], expected)
    chosen: int | Pick | None
    if agent.TWO_RUNS:  # §12.9: two runs, the evaluator's logic pair on a difference
        two = await rederive_two.choose(inputs, frame, s.old.id, runs, trace)
        judged = two.evaluated.ledger if two.evaluated else []
        await rederive_spend.record(s.cr, judged)
        chosen = two.pick
        attrs = rederive_spend.attrs(derived, judged)
        attrs["verdict"] = two.pick.verdict if two.pick else None
    else:
        chosen = cells.canonical(runs)
    found = _cells(s, frame, diffs, runs, chosen)
    if found is None:
        return "provider_error", attrs
    hashes = [rl.code_hash for d in derived for rl in d.run.logic]
    outcome, counts = _stored("ok", await _finish(s, sha, found, hashes))
    return outcome, attrs | counts


async def rederive(
    *,
    cr_id: str,
    system: str,
    commit: str,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> None:
    """The queue job. Safe to run twice: a system already re-derived at ``commit``, a
    contract superseded or unsigned, or a system with no connection is left alone. A
    failed sync, a code index missing or unreadable, the sandbox down or provider errors
    store nothing, so Run checks queues it again."""
    with (
        tracing.job("rederive", traceparent, cr_id=cr_id) as trace,
        bound(cr_id=cr_id, request_id=request_id, trace_id=trace),
    ):
        started = await _start(cr_id, system, commit)
        if isinstance(started, str):
            log.info("contract.rederived", outcome="skipped", attrs={"reason": started})
            return
        synced = await rederive_read.synced(
            started.connection,
            rederive_checks.resource(system),
            {"request_id": request_id, "traceparent": traceparent},
        )
        if synced is None or synced.sha is None:
            log.warning(
                "contract.rederived", outcome="error", error={"kind": "sync_failed"}
            )
            return
        if synced.sha == started.read_at:  # no model is called for no news
            log.info("contract.rederived", outcome="skipped", attrs={"reason": "read"})
            return
        outcome, attrs = await _derive(started, synced.sha, trace)
        attrs = {"kind": started.old.kind, "moved": synced.sha != commit} | attrs
        if outcome in {"ok", "identical", "refs_gone"}:
            log.info("contract.rederived", outcome="ok", attrs={"how": outcome} | attrs)
        elif outcome == "moved_on":
            log.info("contract.rederived", outcome="skipped", attrs=attrs)
        else:
            log.warning(
                "contract.rederived",
                outcome="error",
                error={"kind": outcome},
                attrs=attrs,
            )
