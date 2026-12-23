"""Whether a simulation held (CR-1061's SIM-0027): code's verdict on whether its runs
leave anything to show as results or build a contract from, and each run's failure.
Pure: a row in, nothing called; computed on read, never stored.

- **k = 3 rows** (``canonical``): held when at least one cell of the request's own
  scenarios is ``agreed`` or ``majority``. A signed contract's inherited cases
  (``I-``, ADR 0015 §4) never count: they say nothing about this change. Cells, not
  ``Run.ok``, decide: ``ok`` is false once any one system fails, so Run 1 failing one
  system and Run 2 another still corroborate every cell. Not held reads
  ``too_few_runs`` when fewer than ``MIN_PASSING`` runs passed whole, else
  ``no_agreement``.
- **Two-run rows** (``picks``): held when at least one pick isn't ``left_out``. A
  ``single`` pick counts: one run passed that system and stands alone, its cells read
  ``single``, "one run, not cross-checked" (ADR 0012 §12.2 step 6).
  A close call left out after the round drops only its differing cases (§12.14 row 5,
  as ``cells.split`` does for the contract): a case both runs agree on, of the
  request's own, still holds (CR-1075's SIM-0077: 22 of 23 agreed, and it read "didn't
  hold"). Else ``too_few_runs``.

A run's failure is said in fixed words by its stored kind; its structured fields come
from the run's own cells or code's fixed problem lines, never the failure's text (which
quotes the code, a record or a model's reply). Only an exception's class name is sent.
"""

import re

from pydantic import TypeAdapter

from core.agents.protolab import pick
from core.agents.protolab.accept import WAIVED
from core.agents.protolab.errors import REASONS, error_kind
from core.agents.protolab.schemas import (
    INHERITED_ID,
    Cell,
    Failure,
    Frame,
    Run,
    RunCell,
)
from core.cr.pick_schemas import Held, NotHeld, RunFailure
from core.cr.pick_view import FAILED_GATE
from core.db.cr_rows import SimulationRow

MIN_PASSING = 2
"""k = 3: the runs that must pass for a cell to be ``majority``."""
HOLDS = frozenset({"agreed", "majority"})
WORDS = {  # in the order a run's failure is told: the first kind it has
    "provider_error": "The model didn't answer",
    "schema_invalid": "Its reply wasn't in the shape asked for, after its retry",
    "execution": FAILED_GATE["execution"],
}
OTHER = "It failed a check, after its retry"
"""A kind with no words of its own, nor a gate's."""
UNKNOWN = "unknown"
"""A run stored not ``ok`` with no failure that says why (an old row)."""
READS_PROPOSED = re.compile(r"^as_is reads proposed ([\w.]+): ", re.MULTILINE)
"""``accept.logic_problems``'s line: today's code read an object the change adds."""
GATES: dict[str, str] = {**FAILED_GATE}
_RUNS = TypeAdapter(list[Run])
_CELLS = TypeAdapter(list[Cell])


def _counts(run: Run, f: Failure) -> dict[str, object]:
    """An execution failure's records, half and class, from the run's cells on its
    system (the request's own: an inherited case's failure never refuses a run); a
    trace problem (no cell errored) is check ``trace``."""
    mine: list[RunCell] = [
        c
        for c in run.cells
        if c.system == f.system and not c.scenario.startswith(INHERITED_ID)
    ]
    if not mine:  # refused before it ran (the AST lint): nothing to count
        return {}
    errors = [
        (half, e)
        for c in mine
        for half, e in (("as_is", c.as_is.error), ("to_be", c.to_be.error))
        if e is not None
    ]
    if not errors:
        return {"check": "trace"}
    halves = {h for h, _ in errors}
    first = error_kind(errors[0][1])
    return {
        "records": sum(
            c.as_is.error is not None or c.to_be.error is not None for c in mine
        ),
        "of": len(mine),
        "half": halves.pop() if len(halves) == 1 else None,
        "error_class": None if first in REASONS or first == "error" else first,
    }


def _structured(run: Run, f: Failure) -> dict[str, object]:
    if f.kind == "execution":
        return _counts(run, f)
    if f.kind == "schema_invalid" and (m := READS_PROPOSED.search(f.detail)):
        return {"check": "as_is_reads_proposed", "object": m[1], "half": "as_is"}
    return {}


def failure(run: Run) -> RunFailure | None:
    """Why ``run`` didn't pass, in code's words; None when it passed (a dropped draft
    or line doesn't count against it)."""
    if run.ok:
        return None
    found = [f for f in run.failures if f.kind not in WAIVED]
    if not found:
        return RunFailure(kind=UNKNOWN, words=OTHER)
    first = next((f for k in WORDS for f in found if f.kind == k), found[0])
    words = WORDS.get(first.kind) or GATES.get(first.kind) or OTHER
    extra = _structured(run, first)
    if extra.get("check") == "trace":
        words = FAILED_GATE["trace"]
    return RunFailure.model_validate({"kind": first.kind, "words": words, **extra})


def _agreed(row: SimulationRow, runs: list[Run], picks: list[pick.Pick]) -> bool:
    """Whether both runs agree on a case of the request's own, under ``picks``."""
    specs = Frame.model_validate(row.frame).outputs if row.frame else []
    return any(
        c.agreement == "agree" and not c.scenario.startswith(INHERITED_ID)
        for c in pick.cells(runs, picks, specs)
    )


def _reason(row: SimulationRow, runs: list[Run]) -> NotHeld | None:
    if row.picks is not None:
        picks = pick.stored(row)
        standing = any(not p.left_out for p in picks)
        return None if standing or _agreed(row, runs, picks) else "too_few_runs"
    cells = _CELLS.validate_python(row.cells.get("cells", [])) if row.cells else []
    own = [c for c in cells if not c.scenario.startswith(INHERITED_ID)]
    if any(c.agreement in HOLDS for c in own):
        return None
    return "too_few_runs" if sum(r.ok for r in runs) < MIN_PASSING else "no_agreement"


def held(row: SimulationRow) -> Held:
    """Whether ``row`` held, and why not."""
    reason = _reason(row, _RUNS.validate_python(row.runs))
    return Held(held=reason is None, reason=reason)


def refusal(row: SimulationRow) -> str | None:
    """Why ``row`` can't be built into a contract, in plain words; None when it held."""
    reason = _reason(row, runs := _RUNS.validate_python(row.runs))
    if reason is None:
        return None
    if reason == "no_agreement":
        return f"{row.id} didn't hold: no case had two runs agree"
    if row.picks is not None:
        return f"{row.id} didn't hold: no system has a run to build from"
    passed = sum(r.ok for r in runs)
    return f"{row.id} didn't hold: {passed} of {len(runs)} runs passed"
