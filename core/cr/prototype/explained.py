"""What explains an inherited case's change (ADR 0015 §4's ``explained_by``), by code.
Pure: no I/O, no model, no sandbox.

Only this CR's own say explains a change: a param whose source is this CR's request or
one of its decisions, and whose value that source really states
(``signed_check.own_value``: a flag or null needs a decision priced by option). An
open question explains nothing until it is answered (then it is a decision); a cite
(today's code), an assumption or a ``{contract}`` param (the signed value itself)
never does. And ``inherited.compare`` reads a case whose picked as-is already gives
its to-be as moved by nothing this CR said, whatever the trace says.

- **A param the baseline signed** explains a case when its value differs from the
  signed one and the picked to-be trace of that record uses it.
- **A param new to the frame** has no signed value to differ from, so being used
  isn't enough: it explains a case only when it moved a figure on that record, a
  trace step that uses it giving a figure unlike every figure that step uses (an
  earlier step's or a record field's). A cap step that leaves the commission as it was
  explains nothing.

An empty ``explained_by`` reads "not explained by this request's decisions".
"""

from collections.abc import Collection, Mapping, Sequence

from pydantic import JsonValue, TypeAdapter, ValidationError

from core.agents.protolab.checks import same
from core.agents.protolab.figures import displayed
from core.agents.protolab.inputs import DecisionIn
from core.agents.protolab.schemas import (
    Frame,
    FromDecision,
    FromRequest,
    Param,
    Scalar,
    TraceStep,
)
from core.agents.protolab.signed_check import own_value
from core.cr.contract_schemas import DecisionCapture
from core.db.cr_rows import ContractRow

_PARAMS = TypeAdapter(list[Param])
_DECISIONS = TypeAdapter(list[DecisionCapture])
_TRACE = TypeAdapter(list[TraceStep])
_THIS_CR = (FromRequest, FromDecision)


def explains(
    frame: Frame,
    contract: ContractRow,
    decisions: Sequence[DecisionIn],
    bound: Sequence[Param] = (),
) -> tuple[dict[str, str], list[str]]:
    """The new frame's params that may explain a change, each with how
    ``explained_by`` names it (a decision on a key the baseline didn't capture by its
    label, else the param), and the ones new to the frame (``fresh``)."""
    before = {p.name: p.value for p in _PARAMS.validate_python(contract.params)}
    keys = {d.key for d in _DECISIONS.validate_python(contract.decisions)}
    by_label = {d.label: d.key for d in decisions}
    texts = {d.label: d.text for d in decisions}
    out: dict[str, str] = {}
    fresh: list[str] = []
    for p in frame.params:
        src = p.source
        if not isinstance(src, _THIS_CR) or not own_value(p, texts, bound):
            continue
        new = p.name not in before
        if not new and same(before[p.name], p.value):
            continue
        uncaptured = (
            isinstance(src, FromDecision) and by_label.get(src.decision) not in keys
        )
        out[p.name] = (
            src.decision if isinstance(src, FromDecision) and uncaptured else p.name
        )
        if new:
            fresh.append(p.name)
    return out, fresh


def _figure(value: object) -> str | None:
    """A figure as code compares it; None for a flag, text or nothing."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    return displayed(value)


def _moved(steps: Sequence[TraceStep], name: str, record: Mapping[str, Scalar]) -> bool:
    """Whether ``name`` moved a figure on this record: a step that uses it gives a
    figure unlike every figure it uses. Note: read from the model-written trace; a
    counterfactual re-run without the param is the upgrade, once the comparison can
    call the sandbox."""
    values = {s.step: s.value for s in steps}
    for s in steps:
        mine = _figure(s.value)
        if name not in s.uses or mine is None:
            continue
        given = [values.get(u) if isinstance(u, int) else record.get(u) for u in s.uses]
        figures = {f for v in given if (f := _figure(v)) is not None}
        if figures and mine not in figures:
            return True
    return False


def explained_by(
    explaining: Mapping[str, str],
    fresh: Sequence[str],
    trace: JsonValue,
    record: Mapping[str, Scalar],
    rounded: Collection[str] = (),
) -> list[str]:
    """How ``explained_by`` names what explains one changed case, from its picked
    to-be ``trace`` on its ``record``; empty when nothing this CR said does.
    ``rounded`` names the rounding params of the outputs that moved (0.7.0): code
    rounds by them after the run, so no trace uses them, and one this CR's own words
    changed explains the case, a new one too (its output moved)."""
    try:
        steps = _TRACE.validate_python(trace)
    except ValidationError:
        return []
    used = {u for s in steps for u in s.uses if isinstance(u, str)}
    return sorted(
        {
            how
            for name, how in explaining.items()
            if name in rounded
            or (name in used and (name not in fresh or _moved(steps, name, record)))
        }
    )
