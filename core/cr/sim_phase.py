"""A simulation's phase, read, never stored (ADR 0012 §12.15 d): ``done`` once its
``outcome`` is set, ``evaluating`` while the provisional view (``interim``) is set, and
``running`` otherwise. ``as_shown`` swaps the interim's columns in while it evaluates,
for its two readers only: Simulate's view and the Timeline's call input. Every other
reader keeps the real columns, which stay null until the finish, so nothing that
takes a non-null ``cells`` or ``picks`` for a finished run sees provisional picks."""

from typing import Literal

from core.db.cr_rows import SimulationRow

type Phase = Literal["running", "evaluating", "done"]
SHOWN = ("frame", "records", "record_source", "runs", "cells", "picks", "cases")
"""The interim's columns ``as_shown`` swaps in (``baselines`` too)."""


def phase(row: SimulationRow) -> Phase:
    if row.outcome is not None:
        return "done"
    return "evaluating" if row.interim is not None else "running"


def as_shown(row: SimulationRow) -> SimulationRow:
    """The row with the interim's columns while it evaluates; the row otherwise."""
    if phase(row) != "evaluating" or row.interim is None:
        return row
    view = row.interim
    update = {k: view[k] for k in SHOWN if k in view}
    if isinstance(view.get("baselines"), list):
        update["baselines"] = view["baselines"]
    return row.model_copy(update=update)
