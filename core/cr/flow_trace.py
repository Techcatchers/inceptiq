"""Trace one scenario: each picked cell's as-is and to-be
traces as ordered steps, then its outputs. Keyed by step, never by node, so a node a
trace visits twice (SIM-0027's two ``orders.status`` steps) keeps both.
Pure, as ``core.cr.flow``: every value is the sandbox's, formatted by code."""

from collections.abc import Mapping

from pydantic import JsonValue

from core.agents.protolab import rounding
from core.agents.protolab.output_checks import unit_in
from core.agents.protolab.schemas import Outputs, OutputSpec, Scalar
from core.cr import flow
from core.cr.conformance import Pinned
from core.cr.sim_schemas import FlowTrace, TraceOutputOut, TraceStepOut

NOT_SET = "Not set"


def _value(value: Scalar, unit: str | None) -> str:
    return NOT_SET if value is None or value == "" else flow.shown(value, unit)


type Rules = Mapping[str, rounding.Rule | None]


def _computed(
    value: Scalar, outputs: Outputs | None, p: Pinned, rules: Rules
) -> str | None:
    """The unit of the output a trace's last step computes: the first output whose
    returned value is that step's, of the same type, a decimal one as code rounded it
    (``rules``: the to-be's, none for the as-is; the trace keeps the logic's figure).
    Note: a guess from the value; a ``TraceStep.unit`` the run writes (a PROTOLAB
    schema change) is the fix."""
    found = outputs or {}
    return next(
        (
            unit_in(o, found)
            for o in p.frame.outputs
            if o.name in found
            and type(found[o.name]) is type(value)
            and found[o.name]
            == (rounding.rounded(value, rules[o.name]) if o.name in rules else value)
        ),
        None,
    )


def _steps(
    p: Pinned,
    trace: JsonValue,
    outputs: Outputs | None,
    units: Mapping[str, str | None],
    rules: Rules,
) -> list[TraceStepOut]:
    alias = flow.aliases(p)
    steps = flow.steps_of(trace)
    out: list[TraceStepOut] = []
    for i, s in enumerate(steps):
        node = alias.get(s.node, s.node)
        unit = units.get(node)
        if unit is None and i == len(steps) - 1:
            unit = _computed(s.value, outputs, p, rules)
        out.append(
            TraceStepOut(
                step=s.step,
                label=s.label,
                node=node,
                value=_value(s.value, unit),
                uses=[u if isinstance(u, int) else alias.get(u, u) for u in s.uses],
            )
        )
    return out


def _output(
    spec: OutputSpec,
    today: Outputs | None,
    after: Outputs | None,
    rule: rounding.Rule | None,
) -> TraceOutputOut:
    name = spec.name

    def one(found: Outputs | None) -> str:
        if not found or name not in found:
            return flow.NOT_COMPUTED
        return _value(found[name], unit_in(spec, found))

    rounded = rounding.described(rule) if rule and after and name in after else None
    return TraceOutputOut(
        name=name, today=one(today), after=one(after), rounded=rounded
    )


def trace(p: Pinned) -> list[FlowTrace]:
    """One entry per scenario and system that ran on its picked run, in scenario then
    system order; a refused cell has none."""
    units = {k: v.unit for k, v in flow.catalog(p).items()}
    after = rounding.rules(p.frame, {x.name: x.value for x in p.frame.params})
    today = rounding.unrounded(p.frame)
    return [
        FlowTrace(
            scenario=c.scenario,
            system_id=c.system,
            today=_steps(p, c.as_is.trace, c.as_is.outputs, units, today),
            after=_steps(p, c.to_be.trace, c.to_be.outputs, units, after),
            outputs=[
                _output(o, c.as_is.outputs, c.to_be.outputs, after.get(o.name))
                for o in p.frame.outputs
            ],
        )
        for c in flow.picked_cells(p)
    ]
