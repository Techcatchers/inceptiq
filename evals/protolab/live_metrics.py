"""PROTOLAB 0.6.2's live-shaped metrics (``live.evalset.json``), all code, on the
outcome as the job would store it. Recorded for every set; ``test_protolab_live``
gates them at 1 per case where they apply (``GATED``):

- ``decisions_used_run<n>``: the share of the frame's decided params (a decision in
  force's or a signed contract's, ``checks.decided``) that run n's to-be programs use:
  read as a key and not only into a name nothing reads (``checks.key_reads``, stricter
  than ``SimRunSystemOut.params_read``, which counts a name in a trace step's ``uses``;
  CR-1061's Run 2 read decided params and never used them). None with no decided
  param.
- ``outputs_declared``: the share of the frame's text outputs (``enum``, ``str``) that
  list their values (CR-1060, CR-1061: codes against a decision's words). None with
  none.
- ``currency_per_record`` (0.6.5): where each record's money is in its own currency,
  1 when a money output names an output of at least two ISO 4217 codes
  (``output_checks.currency_problems`` holds the rest). None elsewhere.
- ``proposes_nothing`` (0.7.1): where the request changes nothing yet, 1 when the
  frame cites where it says so and no run proposes a change. None elsewhere.
- ``as_is_run<n>`` (``metrics._as_is_runs``): run n's own as-is against the case's
  labelled figures, where the picked cells' ``as_is_fidelity`` hides a run that
  followed the request's claim about today (CR-1062).
"""

from collections.abc import Mapping

from core.agents.protolab.checks import decided, key_reads
from core.agents.protolab.output_checks import TEXT
from core.agents.protolab.schemas import Frame
from core.cr.prototype.pipeline import Outcome

GATED = (
    "as_is_run",
    "decisions_used_run",
    "outputs_declared",
    "currency_per_record",
    "proposes_nothing",
)
"""The live set's per-case gates, by metric prefix."""


def _per_record(frame: Frame) -> float:
    codes = {o.name: o.values or [] for o in frame.outputs}
    return float(
        any(
            o.currency is not None and len(codes.get(o.currency, [])) >= 2
            for o in frame.outputs
        )
    )


def _nothing(done: Outcome, frame: Frame) -> float:
    """1 when the frame cites where the request changes nothing and no run proposes a
    change: no draft, no change needed (0.7.1)."""
    proposed = any(
        rl.logic.draft is not None or rl.logic.change.needed
        for run in done.runs
        for rl in run.logic
    )
    return float(frame.no_change is not None and not proposed)


def live_scores(
    done: Outcome, *, per_record_currency: bool = False, no_change: bool = False
) -> dict[str, float | None]:
    frame = done.frame
    if frame is None:
        return {}
    text = [o for o in frame.outputs if o.type in TEXT]
    out: dict[str, float | None] = {
        "outputs_declared": sum(bool(o.values) for o in text) / len(text)
        if text
        else None
    }
    out["currency_per_record"] = _per_record(frame) if per_record_currency else None
    out["proposes_nothing"] = _nothing(done, frame) if no_change else None
    names = set(decided(frame))
    for n, run in enumerate(done.runs, 1) if names else ():
        found = {
            name
            for rl in run.logic
            for name, used in key_reads(rl.logic.to_be.code, names).items()
            if used
        }
        out[f"decisions_used_run{n}"] = len(found) / len(names)
    return out


def failed(scores: Mapping[str, float | None]) -> list[str]:
    """The ``GATED`` metrics below 1."""
    return sorted(
        m for m, v in scores.items() if m.startswith(GATED) and v is not None and v < 1
    )
