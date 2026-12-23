"""Two runs' recorded metrics (ADR 0012 §12.10), all code, on the outcome as the job
would store it: what Run 2's cases added, how many split the two programs, whether the
cases were refused, and the picks' verdicts. Recorded, not gated: step 7's paid runs
set their levels. None on a k = 3 outcome."""

from core.agents.protolab import pick
from core.agents.protolab.case_schemas import RUN2_PREFIX
from core.cr.prototype.pipeline import Outcome


def case_scores(done: Outcome) -> dict[str, float | None]:
    if done.pick_rows is None:
        return {}
    stored, frame, matrix = done.cases, done.frame, done.matrix
    out: dict[str, float | None] = {
        "cases_refused": None if stored is None else float(stored.accepted is None),
        "frame_swapped": float(done.frames > 1),
    }
    if done.outcome != "ok" or frame is None or matrix is None:
        return out
    theirs = {s.id for s in frame.scenarios if s.id.startswith(RUN2_PREFIX)}
    split: set[str] = set()
    if len(done.runs) == 2:
        for system in {c.system for c in matrix.cells}:
            found = pick.differing(done.runs[0], done.runs[1], system, frame.outputs)
            split |= theirs & found.keys()
    picks = done.pick_rows
    cells = matrix.cells
    return out | {
        "cases_added": float(len(theirs)),
        "cases_split": float(len(split)),
        "close_calls": float(sum(p.verdict == "close_call" for p in picks)),
        "single_systems": sum(p.verdict == "single" for p in picks) / len(picks)
        if picks
        else None,
        "generator_agreement": sum(c.agreement == "agree" for c in cells) / len(cells)
        if cells
        else None,
        "claims_dropped_other": float(done.dropped_other),
    }
