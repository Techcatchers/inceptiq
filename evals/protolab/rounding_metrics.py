"""A decimal output's rounding, scored (0.7.0, CR-1063's SIM-0048), on cases with
``expect.rounding``. All code, on the stored artifacts. The rule is the change's: it
rounds the to-be, never the as-is, which is today's code (``as_is_fidelity`` labels its
real figures).

- ``result_first``: the request's result is the frame's first output (CR-1063 declared
  an intermediate before it);
- ``rounding_declared``: that output has a rounding whose params hold the expected
  places and one of the expected modes;
- ``outputs_rounded``: the share of its stored to-be figures, every run's cells,
  written plainly with exactly those places. A regression guard on code's own
  rounding (``execute.outputs_of``), not a measure of the model: it reads 1 whenever
  the rule is declared and code applies it;
- ``to_be_rounded``: the share of the labelled records whose shown to-be is exactly
  the labelled figure (6.666… rounded down to one place is 6.6, never 6.7).
"""

from decimal import Decimal, InvalidOperation

from core.agents.protolab.schemas import Frame, OutputSpec
from core.cr.prototype.pipeline import Outcome
from evals.protolab.cases import Case


def _rounded(value: object, places: int) -> bool:
    if not isinstance(value, str) or "e" in value.casefold():
        return False
    try:
        return Decimal(value).as_tuple().exponent == -places
    except InvalidOperation:
        return False


def _labelled(want: dict[str, str], name: str, done: Outcome) -> float | None:
    if not want or done.frame is None or done.matrix is None:
        return None
    hits = 0
    for rid, figure in want.items():
        ids = {s.id for s in done.frame.scenarios if s.record_id == rid}
        shown = [c.to_be for c in done.matrix.cells if c.scenario in ids]
        hits += bool(shown) and all(
            o is not None and o.get(name) == figure for o in shown
        )
    return hits / len(want)


def _result(frame: Frame, name: str) -> OutputSpec | None:
    """The request's result: the output the case names, else the frame's first output
    when it's a decimal with a rounding rule (0.7.0 asks for the result first). A frame
    names it its own way (``margin_pct`` for ``margin_percent``, 25 Nov), and every
    score read 0 on the name alone."""
    named = next((o for o in frame.outputs if o.name == name), None)
    if named is not None:
        return named
    first = frame.outputs[0] if frame.outputs else None
    ruled = first is not None and first.type == "decimal" and first.rounding is not None
    return first if ruled else None


def rounding_scores(case: Case, done: Outcome) -> dict[str, float | None]:
    want = case.expect.rounding
    frame = done.frame
    if want is None or frame is None:
        return {}
    places = want["places"]
    spec = _result(frame, want["output"])
    name = spec.name if spec is not None else want["output"]
    params = {p.name: p.value for p in frame.params}
    rule = spec.rounding if spec is not None else None
    declared = rule is not None and (
        params.get(rule.places) == places and params.get(rule.mode) in want["modes"]
    )
    figures = [
        c.to_be.outputs[name]
        for r in done.runs
        for c in r.cells
        if c.to_be.outputs is not None and name in c.to_be.outputs
    ]
    return {
        "result_first": float(spec is not None and frame.outputs[0].name == spec.name),
        "rounding_declared": float(declared),
        "outputs_rounded": sum(_rounded(v, places) for v in figures) / len(figures)
        if figures
        else None,
        "to_be_rounded": _labelled(want.get("to_be", {}), name, done),
    }
