"""Check 10 (ADR 0015 §4): the frame keeps the signed skeleton, so the signed scenarios
code runs again after it still fit. Pure: no model, no sandbox.

- ``source_problems`` is check 1 for the ``{contract}`` source: it names a contract a
  ``<signed>`` block was sent for, which holds a param of that name and value that it
  decided (``DECIDED``; never a cite, an assumption or an open question). Never
  waived: it ties a figure to where it came from.
- ``problems`` is check 10: each baseline's record fields and outputs under the same
  name and type, and each param it decided under the same name and value, unless this
  CR's own say gives it a new one (``own_value``). A frame may add to them. Waived on
  the last reply (``derive.frame``): after the one retry the frame stands, and an
  inherited case that no longer fits is left out with its reason
  (``core.cr.prototype.inherited.join``), so check 10 never fails a simulation.
"""

import json
from collections.abc import Collection, Mapping

from core.agents.protolab.checks import same, value_in
from core.agents.protolab.inputs import Inputs, Signed
from core.agents.protolab.schemas import (
    Assumed,
    Frame,
    FromContract,
    FromDecision,
    FromQuestion,
    FromRequest,
    Param,
)

DECIDED = (FromDecision, FromContract, FromRequest)
"""A signed contract's terms (the architect, 21 Nov): a param its decisions, its
request's words or a contract it inherited set. The hero rate "8%" is one, so a
follow-up changes it only in its own words or a decision. A cite is that day's code."""


def own_value(
    param: Param, decisions: Mapping[str, str], bound: Collection[Param] = ()
) -> bool:
    """Whether this CR's own say states ``param``'s value: a bound decision as code bound
    it, a request quote or a decision's text that holds it, or an open question's
    option. A flag or null states nothing in text (``value_in`` passes it anywhere), so
    it needs a decision or question priced by option."""
    if param in bound:
        return True
    src, value = param.source, param.value
    if isinstance(value, bool) or value is None:
        return isinstance(src, FromDecision | FromQuestion) and any(
            same(value, v) for v in (src.by_option or {}).values()
        )
    match src:
        case FromRequest(request=quote):
            return value_in(value, quote)
        case FromDecision(decision=label):
            return label in decisions and value_in(value, decisions[label])
        case FromQuestion(by_option=options):
            return any(same(value, v) for v in options.values())
        case _:
            return False


def source_problems(frame: Frame, signed: Collection[Signed]) -> list[str]:
    """Check 1 on every ``{contract}`` param."""
    sent = {s.contract: {p.name: p for p in s.params} for s in signed}
    problems: list[str] = []
    for p in frame.params:
        if not isinstance(p.source, FromContract):
            continue
        label = p.source.contract
        params = sent.get(label)
        was = None if params is None else params.get(p.name)
        if params is None:
            problems.append(f"param {p.name}: contract {label} wasn't sent")
        elif was is None or not was.decided:
            problems.append(f"param {p.name}: {label} decided no param {p.name}")
        elif not same(p.value, was.value):
            problems.append(
                f"param {p.name}: {label} signed it as {json.dumps(was.value)}"
            )
    return problems


def _names(frame: Frame, s: Signed) -> list[str]:
    """The skeleton's record fields and outputs, by name and type."""
    c = s.contract
    kinds = (
        (
            "field",
            {f.name: f.type for f in frame.record_schema.fields},
            [(f.name, f.type) for f in s.record_schema.fields],
        ),
        (
            "output",
            {o.name: o.type for o in frame.outputs},
            [(o.name, o.type) for o in s.outputs],
        ),
    )
    found: list[str] = []
    for kind, mine, theirs in kinds:
        for name, typed in theirs:
            got = mine.get(name)
            if got is None:
                found.append(
                    f"signed {kind} {name} ({c}) is missing: keep it under the"
                    f" same name, of type {typed}, unless the request removes it"
                )
            elif got != typed:
                found.append(f"signed {kind} {name} ({c}) must stay of type {typed}")
    return found


def _decided(frame: Frame, s: Signed, inputs: Inputs) -> list[str]:
    """The skeleton's decided params, by name and value, unless this CR's own say
    gives one a new value."""
    c = s.contract
    params = {p.name: p for p in frame.params}
    decisions = {d.label: d.text for d in inputs.decisions}
    found: list[str] = []
    for p in s.params:
        if not p.decided:
            continue
        got = params.get(p.name)
        keep = f'value {json.dumps(p.value)} and source {{"contract": "{c}"}}'
        if got is None:
            found.append(
                f"signed param {p.name} ({c}) is missing: keep it with {keep},"
                " unless the request or a decision changes it"
            )
        elif isinstance(got.source, Assumed):
            found.append(
                f"signed param {p.name} ({c}) was decided: never assume it; keep {keep}"
            )
        elif not same(got.value, p.value) and not own_value(
            got, decisions, inputs.bound
        ):
            found.append(
                f"signed param {p.name} ({c}) must keep {keep}: only the"
                " request's own words or a decision may change it"
            )
    return found


def problems(frame: Frame, inputs: Inputs) -> list[str]:
    """Check 10: what the frame dropped, renamed, retyped or re-valued of each signed
    skeleton; empty when it keeps them all."""
    found = [
        x
        for s in inputs.signed
        for x in (*_names(frame, s), *_decided(frame, s, inputs))
    ]
    return list(dict.fromkeys(found))
