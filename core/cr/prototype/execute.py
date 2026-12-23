"""Running one system's logic in the sandbox (ADR 0012 §3, §4): both programs on every
scenario, as-is without proposed fields and to-be with them, the to-be also under the
sweep's alternative param values; then check 4's trace on each call. Shared by the full
simulation (``pipeline.py``) and the keep's re-run with no model (``reuse.py``).
Only this package imports ``core.sandbox`` (§8.3)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from core.agents.protolab import rounding
from core.agents.protolab.accept import ENTRY, proposed_fields, trace_problems
from core.agents.protolab.errors import REASONS, error_kind
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.output_checks import enum_problems
from core.agents.protolab.schemas import (
    Execution,
    Frame,
    Logic,
    Outputs,
    RunCell,
    Scalar,
)
from core.cr.prototype import matrix as sim_matrix
from core.cr.prototype.matrix import AltKey
from core.sandbox import Call, CallResult, CodeRefused, Output, OutputValue, Sandbox

type Plan = list[tuple[str, list[Scalar]]]


@dataclass
class Ran:
    cells: list[RunCell]
    alts: dict[AltKey, Outputs | None]
    problems: list[str]
    calls: int


def _value(v: OutputValue) -> str | int | bool:
    if isinstance(v, Decimal):
        return str(v)
    return v.isoformat() if isinstance(v, date) else v


type Rules = Mapping[str, rounding.Rule | None]
"""Each decimal output's rounding under one call's params (``rounding.rules``)."""


def outputs_of(result: CallResult, rules: Rules | None = None) -> Outputs | None:
    """A call's outputs as a cell stores them: each decimal output in ``rules``
    rounded by its rule (0.7.0; a to-be call's, never an as-is call's, whose rule is
    None: only an exponent form is written plainly), the one place a sandbox figure
    becomes a cell's. The trace keeps the logic's own figures."""
    if result.outputs is None:
        return None
    rules = rules or {}
    return {
        k: rounding.rounded(v, rules[k]) if k in rules else _value(v)  # pyright: ignore[reportArgumentType] - a decimal output is a Decimal
        for k, v in result.outputs.items()
    }


def execution(result: CallResult, rules: Rules | None = None) -> Execution:
    trace = result.trace if result.error is None else None
    outputs = outputs_of(result, rules)
    return Execution(outputs=outputs, trace=trace, error=result.error)  # pyright: ignore[reportArgumentType] - JSON from the sandbox


def trace_nodes(frame: Frame, system: SystemIn) -> set[str]:
    """What a trace step may name (check 4): a sent piece, a record field, an output or
    any proposed object, whether or not a record field reads it (a to-be may compute
    a proposed line item, CR-1048)."""
    return (
        {p.ref for p in system.pieces}
        | {f.name for f in frame.record_schema.fields}
        | {o.name for o in frame.outputs}
        | set(frame.proposed.fields() if frame.proposed else ())
    )


def _calls(
    frame: Frame,
    plan: Plan,
    cap: int = sim_matrix.MAX_SCENARIOS,
    skip: Collection[str] = (),
) -> tuple[list[Call], list[Call], list[AltKey]]:
    """As-is calls (no proposed field), to-be calls, then the to-be's alternatives
    (never on ``skip``'s scenarios, the inherited cases)."""
    params: dict[str, object] = {p.name: p.value for p in frame.params}
    by_id = {str(r["id"]): r for r in frame.records or []}
    hidden = set(proposed_fields(frame))
    as_is: list[Call] = []
    to_be: list[Call] = []
    for s in frame.scenarios:
        record = by_id[s.record_id]
        # ``sets`` name proposed fields, hidden here; act 6 un-proposes one that now
        # exists (ADR 0012 §6), and the as-is then reads its scenario's value too.
        seen = {**record, **s.sets}
        as_is.append(
            {
                "record": {k: v for k, v in seen.items() if k not in hidden},
                "params": params,
            }
        )
        to_be.append({"record": {**record, **s.sets}, "params": params})
    keys: list[AltKey] = []
    for s in sim_matrix.swept(frame, cap, skip):
        for name, values in plan:
            for index, value in enumerate(values):
                keys.append((s.id, name, index))
                to_be.append(
                    {
                        "record": {**by_id[s.record_id], **s.sets},
                        "params": {**params, name: value},
                    }
                )
    return as_is, to_be, keys


def _problems(
    part: str, r: CallResult, check: dict[str, set[str]], frame: Frame
) -> list[str]:
    """Check 4 on one call: it ran, its trace holds, and (0.6.1) each enum output is
    one of the frame's declared values."""
    if r.error is not None:
        kind = error_kind(r.error)
        reason = REASONS.get(kind, "make it run on every record")
        return [f"{part} raised {kind}: {reason}"]
    found = trace_problems(
        r.trace, nodes=check["nodes"], names=check["names"], allowed=check["allowed"]
    )
    found += enum_problems(outputs_of(r), frame)
    return [f"{part}: {p}" for p in found]


def by_scenario(found: list[tuple[str, list[str]]]) -> list[str]:
    """Each problem once, naming every scenario it failed on (19 Nov, SIM-0026): the
    same line per scenario crowded the retry's ``MAX_PROBLEMS`` out of what to fix."""
    where: dict[str, list[str]] = {}
    for scenario, problems in found:
        for p in problems:
            where.setdefault(p, []).append(scenario)
    return [
        f"scenario{'s' if len(ids) > 1 else ''} {', '.join(ids)}: {p}"
        for p, ids in where.items()
    ]


async def execute(  # noqa: PLR0913 - one execution's inputs, by name
    box: Sandbox,
    frame: Frame,
    logic: Logic,
    system: SystemIn,
    plan: Plan,
    allowed: set[str],
    *,
    cap: int = sim_matrix.MAX_SCENARIOS,
    skip: Collection[str] = (),
) -> Ran:
    """Both programs on every scenario; the to-be also under the plan's alternatives,
    ``skip``'s scenarios aside. ``skip``'s problems never reach ``problems`` (the
    retry's list, which refuses the logic): its cell just reads failed."""
    specs = [Output(o.name, o.type) for o in frame.outputs]
    as_is, to_be, keys = _calls(frame, plan, cap, skip)
    try:
        a = (await box.run(logic.as_is.code, ENTRY, as_is, specs)).results
        b = (await box.run(logic.to_be.code, ENTRY, to_be, specs)).results
    except CodeRefused as refused:
        return Ran([], {}, refused.problems, 0)
    fields = {f.name for f in frame.record_schema.fields}
    check = {
        "nodes": trace_nodes(frame, system),
        "names": fields | {p.name for p in frame.params},
        "allowed": allowed,
    }
    found: list[tuple[str, list[str]]] = []
    run_cells: list[RunCell] = []
    # the to-be is rounded by the requested rule; the as-is is today's code, exactly
    framed = rounding.rules(frame, {p.name: p.value for p in frame.params})
    today = rounding.unrounded(frame)
    for s, x, y in zip(frame.scenarios, a, b, strict=False):
        if s.id not in skip:  # an inherited case's failure reads failed, never refuses
            found.append(
                (
                    s.id,
                    _problems("as_is", x, check, frame)
                    + _problems("to_be", y, check, frame),
                )
            )
        run_cells.append(
            RunCell(
                scenario=s.id,
                system=system.ref.id,
                as_is=execution(x, today),
                to_be=execution(y, framed),
            )
        )
    n = len(frame.scenarios)  # an alternative rounds under its own params
    alts = {
        k: outputs_of(r, rounding.rules(frame, c["params"]))
        for k, r, c in zip(keys, b[n:], to_be[n:], strict=True)
    }
    return Ran(run_cells, alts, by_scenario(found), len(as_is) + len(to_be))


def refuse(ran: Ran) -> Ran:
    """Check 4 or 8 still fails: every cell refused and traceless; no claim proof."""
    gone = {"trace": None}
    run_cells = [
        c.model_copy(
            update={
                "refused": True,
                "as_is": c.as_is.model_copy(update=gone),
                "to_be": c.to_be.model_copy(update=gone),
            }
        )
        for c in ran.cells
    ]
    return Ran(run_cells, {}, ran.problems, ran.calls)
