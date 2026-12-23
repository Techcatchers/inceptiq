"""Act 6 at two runs (ADR 0012 §12.9), behind ``agent.TWO_RUNS``: generator 1 and
generator 2 re-derive one system's as-is on the contract's pinned frame
(``derive_runs`` with ``agent.TWO_LOGIC``; each run voting on the as-is alone), and
code picks the run its cells come from:

- **no run passed:** None, read as k = 3 reads no canonical run (a provider error
  stores nothing; refused logic reads ``not_run``);
- **one passed:** that run (``single``);
- **both passed, no cell differs materially:** Run 1's, the cells ``agree``;
- **they differ:** one evaluator pair scores the ``logic`` section alone, against the
  sources at the new commit (``evaluate.logic_only``). A logic margin above
  ``LOGIC_CLOSE_MARGIN`` picks the higher run (``clear``: the other run's figures in
  ``dissent``); within it, or with no evaluation, the cells the runs differ on read
  ``not_run`` with ``disagree``, since nobody is asked after signing. Cells both runs
  agree on still pass or fail.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.agents.protolab import pick
from core.agents.protolab.cells import CLOSE_CALL
from core.agents.protolab.eval_input import Basis
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Cell, Frame, OutputSpec, Run
from core.cr.prototype import derive, evaluate
from core.cr.prototype.evaluate import Evaluated
from core.cr.prototype.two_runs import passed

DISAGREE = "disagree"
"""Act 6's mark for a cell the runs split on after signing: conformance's ``not_run``
reason, as k = 3's."""


@dataclass(frozen=True)
class Chosen:
    pick: Pick | None
    """None when no run passed."""
    evaluated: Evaluated | None = None
    """The logic-only pair, when the runs differed: its calls are spent."""


async def choose(
    inputs: Inputs, frame: Frame, system: str, runs: Sequence[Run], trace: str
) -> Chosen:
    """The run ``system``'s re-derived cells come from (``runs`` as voted)."""
    ok = [i for i, r in enumerate(runs) if passed(r, system)]
    if not ok:
        return Chosen(None)
    if len(ok) == 1:
        return Chosen(Pick(system=system, run=ok[0], verdict="single", by="single"))
    if not pick.differing(runs[0], runs[1], system, frame.outputs):
        return Chosen(Pick(system=system, run=0, verdict="agree", by="code"))
    basis = Basis(
        inputs=inputs,
        told=derive.without_rows(frame),
        ran=frame,
        runs=runs,
        systems=[system],
    )
    ev = await evaluate.logic_only(basis, trace)
    scores = ev.scores.get(system)
    if scores is None:  # no evaluation: as a close margin
        return Chosen(Pick(system=system, run=0, verdict="close_call", by="code"), ev)
    one, two = scores[0]["logic"], scores[1]["logic"]
    close = abs(one - two) <= pick.LOGIC_CLOSE_MARGIN
    p = Pick(
        system=system,
        run=0 if one >= two else 1,
        verdict="close_call" if close else "clear",
        by="evaluator",
    )
    return Chosen(p, ev)


def shown(
    runs: Sequence[Run],
    chosen: Pick,
    specs: Sequence[OutputSpec],
    waits: Mapping[str, list[str]],
) -> list[Cell]:
    """The system's cells from its picked run (``pick.cells``), a close call's split
    cells marked ``disagree`` (k = 3's mark, one vote each) so conformance reads them
    ``not_run`` with ``disagree``."""
    return [
        c.model_copy(update={"agreement": DISAGREE, "votes": 1})
        if c.agreement == CLOSE_CALL
        else c
        for c in pick.cells(runs, [chosen], specs, waits)
    ]
