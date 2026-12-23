"""Conformance, pure (ADR 0012 §6): each system's as-is, as Simulate showed it, against
the contract's expected outputs. A consumer already right passes; an owner fails and
names the decision; a scenario left out, split or never returned is not run, with
why; a to-be that reads a proposed object waits for it. No database."""

from core.agents.protolab.schemas import Cell, Matrix
from core.cr import conformance
from core.cr.contract_schemas import Behaviour, Outcome
from core.cr.tests.simulation_factory import matrix, simulation_row

EXPECTED = Behaviour(
    statement="Pay 8%",
    outcomes=[
        Outcome(scenario="S1", outputs={"commission_cents": 1_800_000}),
        Outcome(scenario="S2", outputs={"commission_cents": 0}),
    ],
)


def _pinned(cells: list[Cell]) -> conformance.Pinned:
    row = simulation_row(
        cells=Matrix(systems=matrix().systems, cells=cells).model_dump(mode="json")
    )
    p = conformance.pinned(row)
    assert not isinstance(p, str)
    return p


def _edit(where: tuple[str, str], **changes: object) -> list[Cell]:
    return [
        c.model_copy(update=changes) if (c.scenario, c.system) == where else c
        for c in matrix().cells
    ]


def test_each_status() -> None:
    cells = _edit(("S1", "plan"), as_is={"commission_cents": "1800000.00"})
    cells = [
        c.model_copy(update={"waits_for": ["Commission.clawback"]})
        if (c.scenario, c.system) == ("S2", "plan")
        else c
        for c in cells
    ]
    result = conformance.cells(EXPECTED, _pinned(cells))
    status = {(c.scenario, c.system): c for c in result.cells}
    plan = status[("S1", "plan")]
    assert (plan.status, plan.reason) == ("pass", None)  # a consumer, by value
    code = status[("S1", "code")]
    assert (code.status, code.breaks) == ("fail", ["D1"])
    assert (code.as_is, code.to_be) == (
        {"commission_cents": 1_350_000},
        {"commission_cents": 1_800_000},
    )
    waits = status[("S2", "plan")]
    assert (waits.status, waits.waits_for) == (
        "waits_structure",
        ["Commission.clawback"],
    )
    assert (status[("S3", "code")].status, status[("S3", "code")].reason) == (
        "not_run",
        "disagree",
    )
    assert (status[("S3", "plan")].status, status[("S3", "plan")].reason) == (
        "not_run",
        "left_out",  # its runs agreed 2 of 3, but the scenario is out
    )
    count = conformance.count(result, "plan")
    assert (count.passed, count.fail, count.not_run) == (1, 0, 2)
    assert count.model_dump(by_alias=True) == {"pass": 1, "fail": 0, "not_run": 2}


def test_a_failed_call_is_not_run_and_a_running_simulation_has_nothing_to_pin() -> None:
    failed = conformance.cells(EXPECTED, _pinned(_edit(("S1", "code"), as_is=None)))
    cell = next(c for c in failed.cells if (c.scenario, c.system) == ("S1", "code"))
    assert (cell.status, cell.reason) == ("not_run", "failed")
    assert conformance.pinned(simulation_row(outcome=None, canonical=None)) == (
        "SIM-0001 has no canonical run to pin"
    )
