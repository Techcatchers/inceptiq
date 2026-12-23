"""ADR 0015 §4's metrics, all code, on a finished simulation's inherited cases as the
job compares them (``inherited.compare`` on the shown cells):

- ``inherited_fit``: the share of the signed scenarios that ran again, on a case whose
  schema needn't move (gated on the set's mean, >= 0.9);
- ``left_out_expected``: the share left out with the expected reason, where the schema
  must move (recorded);
- ``regression_caught``: every planted scenario reads ``changed`` with nothing
  explaining it (gated, = 1);
- ``unexplained_false``: the cases read ``changed`` and unexplained on a case with no
  planted regression (gated, = 0);
- ``inherited_results``: the share of ``expect.inherited.results`` met (recorded).
"""

from core.cr.contract_schemas import Behaviour
from core.cr.coverage import InheritedCase
from core.cr.prototype import inherited
from core.cr.prototype.pipeline import Outcome
from evals.protolab.cases import Case


def _signed_ids(case: Case) -> list[str]:
    return [
        o.scenario
        for src in case.read.inherited
        for o in Behaviour.model_validate(src.contract.behaviour).outcomes
    ]


def _bare(c: InheritedCase) -> bool:
    return c.result == "changed" and not c.explained_by


def inherited_scores(case: Case, done: Outcome) -> dict[str, float | None]:
    """Empty for a case with no ``expect.inherited``."""
    spec = case.expect.inherited
    if spec is None:
        return {}
    entries = done.baselines
    if done.matrix is not None:
        values = {r.id: r.values for r in done.records}
        entries = inherited.compare(entries, done.matrix, values, done.frame)
    ran = {c.signed_id: c for e in entries for c in e.scenarios}
    left = {x.signed_id: x.reason for e in entries for x in e.left_out}
    signed = _signed_ids(case)
    out: dict[str, float | None] = {}
    if spec.get("fit", True):
        out["inherited_fit"] = sum(i in ran for i in signed) / len(signed)
    else:
        prefix = spec["left_out"]
        hits = sum(left.get(i, "").startswith(prefix) for i in signed)
        out["left_out_expected"] = hits / len(signed)
    if planted := spec.get("planted"):
        out["regression_caught"] = float(
            all(i in ran and _bare(ran[i]) for i in planted)
        )
    else:
        out["unexplained_false"] = float(sum(_bare(c) for c in ran.values()))
    if results := spec.get("results"):
        met = sum(i in ran and ran[i].result == want for i, want in results.items())
        out["inherited_results"] = met / len(results)
    return out
