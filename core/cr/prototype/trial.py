"""Try your own (ADR 0012 §4, §9), on the worker (only it reaches the sandbox; the api
waits on the ``trial`` queue): every run's as-is and to-be code for each system on
one record a person typed, run in the sandbox (proposed fields in the to-be only), with
agreement computed by the matrix's own code. No model call; nothing stored.

The record is untrusted input: the caller validates it against the simulation's
``record_schema`` first (``core.cr.kept.problems``). What comes back is the sandbox's,
untrusted data too: shown as values, never as markup.
"""

import asyncio

from core.agents.protolab import cells, pick, rounding
from core.agents.protolab.accept import ENTRY, proposed_fields
from core.agents.protolab.schemas import (
    Cell,
    Execution,
    Frame,
    Logic,
    Record,
    Run,
    RunCell,
)
from core.cr.conformance import Pinned, pinned
from core.cr.kept import cleaned
from core.cr.prototype.execute import execution
from core.db.cr_rows import SimulationRow
from core.sandbox import Call, CodeRefused, Output, Sandbox, SandboxError

SCENARIO = "try"
"""The record's ID and its cells' scenario."""


class SandboxDownError(Exception):
    """The sandbox (or the queue to the worker that holds it) didn't answer: the api
    says so (503), with no fallback."""


class TryTimeoutError(Exception):
    """No answer in time: the api says so (504)."""


async def _cell(
    box: Sandbox, frame: Frame, logic: Logic, record: Record, *, refused: bool
) -> RunCell:
    specs = [Output(o.name, o.type) for o in frame.outputs]
    params: dict[str, object] = {p.name: p.value for p in frame.params}
    hidden = set(proposed_fields(frame))
    today: Call = {
        "record": {k: v for k, v in record.items() if k not in hidden},
        "params": params,
    }
    after: Call = {"record": dict(record), "params": params}
    try:
        a = (await box.run(logic.as_is.code, ENTRY, [today], specs)).results[0]
        b = (await box.run(logic.to_be.code, ENTRY, [after], specs)).results[0]
    except CodeRefused:  # it passed the lint when it ran: never in practice
        failed = Execution(error="refused")
        return RunCell(
            scenario=SCENARIO, system=logic.system, as_is=failed, to_be=failed
        )
    gone = {"trace": None} if refused else {}
    rules = rounding.rules(frame, params)  # the to-be's: the as-is is today's
    return RunCell(
        scenario=SCENARIO,
        system=logic.system,
        as_is=execution(a, rounding.unrounded(frame)).model_copy(update=gone),
        to_be=execution(b, rules).model_copy(update=gone),
        refused=refused,
    )


async def _run(box: Sandbox, frame: Frame, run: Run, record: Record) -> Run:
    """One run's code on the record; logic refused in the simulation stays refused."""
    refused = {c.system for c in run.cells if c.refused}
    found = await asyncio.gather(
        *(
            _cell(box, frame, rl.logic, record, refused=rl.logic.system in refused)
            for rl in run.logic
        )
    )
    return run.model_copy(update={"cells": list(found)})


async def try_record(
    box: Sandbox, simulation: SimulationRow, record: Record
) -> list[Cell]:
    """One cell per system, as the matrix shows a scenario: a two-run row's picked
    run's outputs and traces with the other's dissent (``pick.cells``, on its stored
    picks), or a k = 3 row's majority with the votes.

    Raises:
        ValueError: the simulation has no picked run (it isn't ``ok``).
        SandboxDownError: the sandbox didn't answer.
    """
    p = pinned(simulation)
    if not isinstance(p, Pinned):
        raise ValueError(p)
    full = {**cleaned(record), "id": SCENARIO}
    try:
        runs = await asyncio.gather(*(_run(box, p.frame, r, full) for r in p.runs))
    except SandboxError as error:
        raise SandboxDownError from error
    if simulation.picks is not None:  # two runs: marked as the matrix marks them
        return pick.cells(runs, pick.stored(simulation), p.frame.outputs)
    return cells.cells(runs, p.picks)
