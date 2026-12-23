"""ADR 0012 §12.9: a cell the runs split on and nobody chose (``cells.split``: k = 3's
``disagree`` or two runs' ``close_call``) is never priced, pinned or passed. Every reader
that leaves a split cell out treats both marks alike: conformance (not run, with the
mark's reason: ``disagree`` or ``close_call``, step 5), the contract's outcomes (each
with its own words), the simulated behaviour; the expense card's is
``test_pricing``'s."""

import pytest

from core.agents.protolab import cells
from core.agents.protolab.schemas import Cell, Matrix
from core.cr import conformance, simulate
from core.cr import contract_build as build
from core.cr.contract_schemas import Behaviour, Outcome
from core.cr.tests.simulation_factory import matrix, simulation_row

MARKS = pytest.mark.parametrize(
    ("mark", "votes"), [("disagree", 1), ("close_call", None)]
)
LEFT_OUT = {
    "disagree": "The runs disagree on Commission code",
    "close_call": "Close call: the two runs read Commission code differently, and "
    "nobody decided which is right",
}
EXPECTED = Behaviour(
    statement="Pay 8%",
    outcomes=[Outcome(scenario="S1", outputs={"commission_cents": 1_800_000})],
)


def _row(mark: str, votes: int | None):
    """Every cell agreed but S1's on the code, marked ``mark``."""
    found = [
        c.model_copy(update={"agreement": mark, "votes": votes})
        if (c.scenario, c.system) == ("S1", "code")
        else c.model_copy(update={"agreement": "agreed", "votes": 3, "dissent": []})
        for c in matrix().cells
    ]
    shown = Matrix(systems=matrix().systems, cells=found).model_dump(mode="json")
    return simulation_row(cells=shown)


def test_split_is_disagree_or_close_call_only() -> None:
    def of(mark: str, votes: int | None = None) -> Cell:
        return matrix().cells[0].model_copy(update={"agreement": mark, "votes": votes})

    assert cells.split(of("disagree", 1))
    assert cells.split(of("close_call"))
    assert not any(
        cells.split(of(m, v))
        for m, v in [("agreed", 3), ("majority", 2), ("agree", None), ("differ", None)]
    )
    assert not cells.split(of("single"))


@MARKS
def test_conformance_never_runs_a_split_cell(mark: str, votes: int | None) -> None:
    p = conformance.pinned(_row(mark, votes))
    assert not isinstance(p, str)
    found = {(c.scenario, c.system): c for c in conformance.cells(EXPECTED, p).cells}
    cell = found["S1", "code"]
    assert (cell.status, cell.reason) == ("not_run", mark)
    assert found["S1", "plan"].status == "fail"  # it ran: today pays gross


@MARKS
def test_the_contract_leaves_a_split_scenario_out(mark: str, votes: int | None) -> None:
    p = conformance.pinned(_row(mark, votes))
    assert not isinstance(p, str)
    kept, left = build.outcomes(p)
    assert "S1" not in {o.scenario for o in kept}
    assert ("S1", LEFT_OUT[mark]) in {(e.scenario, e.reason) for e in left}


@MARKS
def test_the_behaviour_leaves_a_split_scenario_out(
    mark: str, votes: int | None
) -> None:
    kept, left = simulate.outcomes(_row(mark, votes))
    assert "S1" not in {o.scenario for o in kept}
    assert ("S1", "The models disagree") in {(e.scenario, e.reason) for e in left}
