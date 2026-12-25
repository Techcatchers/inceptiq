"""PROTOLAB's simulate job (ADR 0012 §3, §4, §8.5), a queue job on the worker keyed
``simulate:<cr>:<fingerprint>``, so a fingerprint simulates once at a time and a run
for a fingerprint the CR has left is dropped when it starts.

1. **Start** (one transaction): the CR still simulates at that fingerprint; open a
   ``simulation`` row. Then read what PROTOLAB reads (``inputs.py``), no lock held.
2. **Simulate** (``pipeline.py``, no transaction): the frame, the k runs in parallel,
   every scenario by system in the sandbox, the claims checked, the cells compared.
3. **Finish** (one transaction, ``store.py``): the outcome, beside the ledger rows.

``enqueue_if_needed`` is what the CR loop calls after its commits (explore, answers,
understand, a keep; ADR 0012 §8.5); ``rerun`` is Run again. When only kept records
changed, or a close call's answer picked a run, step 2 is ``reuse.py``'s re-run with
no model. ``try_record`` is Try your own: every run's code on one record, nothing
stored. ``core.sandbox`` is imported only in this package (§8.3).
"""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Literal

from pydantic import JsonValue, TypeAdapter

from core import llm, queue, tracing
from core.agents.protolab import agent, scoring
from core.agents.protolab.schemas import Cell, Scalar
from core.blobs import BlobError
from core.cr.prototype import reuse, store, store_interim
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.prototype.store import SIMULATES, fingerprint_of
from core.cr.prototype.trial import SandboxDownError, TryTimeoutError, try_record
from core.db import Session, session_scope
from core.db.cr_rows import CrRow
from core.db.repos import crs, simulations
from core.index_store import IndexMissing
from core.logging import bound, get_logger
from core.sandbox import Sandbox, SandboxError

__all__ = [
    "SIMULATES",
    "SandboxDownError",
    "TryTimeoutError",
    "abort",
    "configure",
    "enqueue",
    "enqueue_if_needed",
    "rerun",
    "sandbox",
    "simulate",
    "try_job",
    "try_on_worker",
]

_LONGEST = max(llm.worst_case_s(m) for m in agent.LOGIC_MODELS)
_SWAP = 2 * llm.worst_case_s(agent.GENERATORS[1]) if agent.TWO_RUNS else 0
_JUDGE = 2 * llm.worst_case_s(agent.EVALUATOR) if agent.TWO_RUNS else 0
TIMEOUT_S = (
    2 * llm.worst_case_s(agent.FRAME.model) + _SWAP + 4 * _LONGEST + _JUDGE + 300
)
"""The frame and its retry (two runs: Run 2's too, §12.4's swap), then each run's
logic, its retry and the execution retry's two (the runs, and Run 2's cases, in
parallel), then (two runs) the evaluator and its retry (both orders in parallel),
plus the sandbox's time."""
TRY_WAIT_S = 20
"""How long Try your own waits on the worker before the api answers 504."""
_CELLS = TypeAdapter(list[Cell])
HEARTBEAT_S = 60
ABANDON_S = TIMEOUT_S
"""A run still running this long after it started outlived its job: its worker died."""
log = get_logger("core.cr.prototype")


@dataclass(frozen=True)
class _Env:
    sandbox: Sandbox | None
    embeddings: bool


_state: dict[str, _Env] = {}


def configure(url: str | None, *, runs_code: bool, embeddings: bool) -> None:
    """The worker's boot: the sandbox client when ``runs_code`` (a code or planning
    plugin is on, so a system's logic can be read), and whether ``what_it_reads``
    embeds the query.

    Raises:
        RuntimeError: ``runs_code`` with no ``url`` (``IQ_SANDBOX_URL``): the worker
            stops at boot, not on PROTOLAB's first run (rule 7).
    """
    _state["env"] = _Env(Sandbox(url) if runs_code else None, embeddings)


def _env() -> _Env:
    try:
        return _state["env"]
    except KeyError:
        msg = "prototype.configure() hasn't run: the worker configures it at boot"
        raise RuntimeError(msg) from None


def _box(env: _Env) -> Sandbox:
    if env.sandbox is None:
        msg = "a simulation exists but no sandbox is configured (IQ_SANDBOX_URL)"
        raise RuntimeError(msg)
    return env.sandbox


def sandbox() -> Sandbox:
    """The worker's sandbox client, for act 6's re-derivation (``core.cr.rederive``).

    Raises:
        RuntimeError: not configured, or no sandbox (``IQ_SANDBOX_URL``).
    """
    return _box(_env())


def _key(cr_id: str, fingerprint: str) -> str:
    return f"simulate:{cr_id}:{fingerprint}"


async def queued(cr: CrRow) -> bool:
    """A simulate job at the CR's fingerprint is queued or running: the stage shows it
    at once after Try again or Run again, before the worker opens its row."""
    return cr.fingerprint is not None and await queue.pending(
        _key(cr.id, cr.fingerprint)
    )


async def enqueue(
    cr_id: str,
    fingerprint: str,
    *,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> bool:
    """Queue a simulation at ``fingerprint``; false when one is queued or running."""
    queued = await queue.enqueue(
        simulate,
        key=_key(cr_id, fingerprint),
        timeout_s=TIMEOUT_S,
        heartbeat_s=HEARTBEAT_S,
        cr_id=cr_id,
        fingerprint=fingerprint,
        request_id=request_id,
        traceparent=traceparent,
    )
    if not queued:
        log.info(
            "queue.enqueue_refused",
            cr_id=cr_id,
            outcome="skipped",
            attrs={"key": "simulate", "reason": "live"},
        )
    return queued


async def _due(session: Session, cr_id: str, *, again: bool) -> str | None:
    """The fingerprint to simulate at, or None: the CR doesn't simulate now (archived,
    or not in a status that simulates), or (unless ``again``) an ``ok`` simulation
    already holds its fingerprint."""
    cr = await crs.get_cr(session, cr_id)
    if cr is None or cr.status not in SIMULATES or cr.archived_at is not None:
        return None
    fp = await fingerprint_of(session, cr)
    if not again and await simulations.latest(session, cr.id, fp, ok_only=True):
        return None
    return fp


async def enqueue_if_needed(
    cr: CrRow, *, request_id: str | None = None, traceparent: str | None = None
) -> bool:
    """After a caller's commit: queue PROTOLAB when the CR is in a status that
    simulates and no ``ok`` simulation holds its current fingerprint (read afresh).
    True when queued."""
    async with session_scope() as session:
        fp = await _due(session, cr.id, again=False)
    if fp is None:
        return False
    return await enqueue(cr.id, fp, request_id=request_id, traceparent=traceparent)


async def abort(cr: CrRow) -> None:
    """After an archive commits: stop the CR's simulation at its current fingerprint,
    queued or running (the job closes its row as ``cancelled``)."""
    async with session_scope() as session:
        fp = await fingerprint_of(session, cr)
    await queue.abort(_key(cr.id, fp))


async def rerun(
    session: Session,
    cr: CrRow,
    *,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> Literal["queued", "running", "not_now"]:
    """Run again (§4): a new simulation row at the same fingerprint, ``ok`` or not;
    ``running`` when one at that fingerprint is already queued or running."""
    fp = await _due(session, cr.id, again=True)
    if fp is None:
        return "not_now"
    queued = await enqueue(cr.id, fp, request_id=request_id, traceparent=traceparent)
    return "queued" if queued else "running"


async def recover() -> None:
    """The worker's backstop (§8.5): runs left running past their job's timeout (a
    dead worker) are closed as abandoned; then every CR in business review whose
    fingerprint, stored or computed, never got a simulation is queued (the key refuses
    one already queued)."""
    async with session_scope() as session:
        before = datetime.now(UTC) - timedelta(seconds=ABANDON_S)
        await simulations.abandon(session, before)
    due: list[tuple[str, str]] = []
    async with session_scope() as session:
        for cr_id, stored in await simulations.never_run(session, SIMULATES):
            fp = stored
            if fp is None:
                cr = await crs.get_cr(session, cr_id)
                assert cr is not None  # noqa: S101 - never_run just read it
                fp = await fingerprint_of(session, cr)
                if await simulations.ran_at(session, cr_id, fp):
                    continue
            due.append((cr_id, fp))
    for cr_id, fp in due:
        await enqueue(cr_id, fp)


def _attrs(done: Outcome) -> dict[str, object]:
    cells = done.matrix.cells if done.matrix else []
    return {
        "runs_ok": sum(r.ok for r in done.runs),
        "cells": len(cells),
        "cells_agreed": sum(c.agreement in {"agreed", "agree"} for c in cells),
        "two_runs": done.pick_rows is not None,
        "frame_swapped": done.frames > 1,
        "cases_accepted": len(done.cases.accepted.scenarios)
        if done.cases and done.cases.accepted
        else 0,  # before check 5; the eval's cases_added is after
        "cases_refused": bool(done.cases and done.cases.accepted is None),
        "cases_duplicates": len(done.cases.duplicate_records)
        + len(done.cases.duplicate_scenarios)
        if done.cases
        else 0,
        "close_calls": sum(p.verdict == "close_call" for p in done.pick_rows or []),
        "single_systems": sum(p.verdict == "single" for p in done.pick_rows or []),
        "claims_dropped_other": done.dropped_other,
        "evaluation": scoring.state(done.evaluation) if done.evaluation else None,
        "order_flips": len(scoring.flips(done.evaluation)),
        "record_source": done.record_source,
        "records_read": sum(r.source.startswith("connection:") for r in done.records),
        "records_fallback": sorted({r.fallback for r in done.records if r.fallback}),
        "claims_dropped": done.dropped,
        "sandbox_calls": done.matrix.sandbox_calls if done.matrix else 0,
        "swept": len(done.swept),
        "refused": sorted({f.kind for r in done.runs for f in r.failures}),
        "first_refused": done.first_refused,
        "unswept": len(done.matrix.unswept) if done.matrix else 0,
        "unrounded": sum(  # decimal outputs with no rounding rule (0.7.0)
            o.type == "decimal" and o.rounding is None for o in done.frame.outputs
        )
        if done.frame
        else 0,
    }


async def simulate(
    *,
    cr_id: str,
    fingerprint: str,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> None:
    """The queue job. Safe to run twice: a CR that moved on is left alone. Its logs
    carry counts and kinds only, never code, records, text or a figure (PRD 16)."""
    with (
        tracing.job("simulate", traceparent, cr_id=cr_id) as trace,
        bound(cr_id=cr_id, request_id=request_id, trace_id=trace),
    ):
        env = _env()
        started = await store.start(cr_id, fingerprint)
        if started is None:
            log.info("simulation.run", outcome="skipped", attrs={"reason": "moved_on"})
            return
        read = None
        try:
            if started.prior is not None and started.lite is not None:
                sandbox = _box(env)
                done = await reuse.rerun(
                    started.prior,
                    started.kept,
                    started.lite,
                    sandbox,
                    started.answered,
                )
            else:
                read = await store.inputs(started, embeddings=env.embeddings)
                shown = partial(  # Simulate shows the runs while the evaluator scores
                    store_interim.evaluating, started.cr, started.simulation_id
                )
                done = await simulate_inputs(read, env.sandbox, trace, on_runs=shown)
            finished = await store.finish(started, done)
        except asyncio.CancelledError:
            await asyncio.shield(store.fail(started, "cancelled"))
            raise
        except SandboxError:
            await store.fail(started, "sandbox_unavailable")
            raise
        except IndexMissing:  # ADR 0018 §4: the explored commit's index is gone
            await store.fail(started, "index_missing")
            raise
        except BlobError:
            await store.fail(started, "index_unavailable")
            raise
        except Exception as error:
            await store.fail(started, llm.failure_kind(error))
            raise
        log.info(
            "simulation.run",
            outcome="ok" if done.outcome in {"ok", "no_logic"} else "error",
            error={"kind": done.error_kind} if done.error_kind else None,
            attrs={
                "outcome": done.outcome,
                "reused": started.prior is not None,
                "guesses_asked": finished.guessed.count("asked"),
                "guesses_unresolved": finished.guessed.count("unresolved"),
                "close_calls_asked": finished.close_calls_asked,
                "close_calls_left_out": finished.close_calls_left_out,
                "plan_basis": read.plan_basis if read else None,
                "plan_refs_dropped": read.plan_dropped if read else 0,
                **_attrs(done),
            },
        )
        if finished.settled:
            await enqueue_if_needed(started.cr, request_id=request_id)


async def try_job(
    *, simulation_id: str, record: dict[str, Scalar]
) -> list[JsonValue] | dict[str, str]:
    """Try your own on the worker, which holds the sandbox (ADR 0012 §2, §9): every
    run's code on ``record``, already checked by the api. No model call; nothing
    stored. It never raises: saq logs a failed job with its arguments, and the
    record is a person's input; ``{"failed": <kind>}`` is the api's 503."""
    try:
        async with session_scope() as session:
            found = await simulations.get(session, simulation_id)
        if found is None:
            return {"failed": "LookupError"}
        cells = await try_record(_box(_env()), found, record)
    except Exception as error:  # noqa: BLE001 - every failure is the 503, by kind
        return {"failed": type(error).__name__}
    return [c.model_dump(mode="json") for c in cells]


async def try_on_worker(simulation_id: str, record: Mapping[str, Scalar]) -> list[Cell]:
    """The api's Try your own: ``try_job`` on the ``trial`` queue, waited for.

    Raises:
        TryTimeoutError: no answer in ``TRY_WAIT_S`` (the job is aborted).
        SandboxDownError: the queue, the worker's sandbox or the job failed.
    """
    try:
        got = await queue.call(
            try_job,
            key=f"try:{uuid.uuid4().hex}",
            wait_s=TRY_WAIT_S,
            queue="trial",
            simulation_id=simulation_id,
            record=dict(record),
        )
    except queue.CallTimeoutError:
        raise TryTimeoutError from None
    except (queue.QueueUnavailableError, queue.JobFailedError) as error:
        raise SandboxDownError(str(error)) from None
    if isinstance(got, dict):
        raise SandboxDownError(str(got.get("failed")))  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType] - JSON
    return _CELLS.validate_python(got)
