"""ADR 0012 §4, §3 check 5, §3b: the k runs compared by code. Votes and agreement per
cell, the canonical run (a refused run never votes), the claim rule, and whether the
runs agree on the proposed structure."""

from core.agents.protolab import cells
from core.agents.protolab.schemas import Execution, Outputs, Run, RunCell

HASH = "0" * 64


def run(*by_cell: tuple[str, Outputs | None], ok: bool = True) -> Run:
    """One run's to-be per scenario (as-is fixed), on system ``code``."""
    return Run(
        model="workhorse",
        ok=ok,
        code_hash=HASH,
        logic=[],
        cells=[
            RunCell(
                scenario=scenario,
                system="code",
                as_is=Execution(outputs={"pay": 1}),
                to_be=Execution(outputs=to_be, error=None if to_be else "boom"),
            )
            for scenario, to_be in by_cell
        ],
    )


def test_agreed_majority_and_disagree_with_the_dissent_shown() -> None:
    runs = [
        run(("S1", {"pay": 5}), ("S2", {"pay": 7}), ("S3", {"pay": 1})),
        run(("S1", {"pay": 5}), ("S2", {"pay": 7}), ("S3", {"pay": 2})),
        run(("S1", {"pay": "5.00"}), ("S2", {"pay": 8}), ("S3", {"pay": 3})),
    ]
    chosen = cells.canonical(runs)
    assert chosen == 0
    found = {c.scenario: c for c in cells.cells(runs, {"code": chosen})}
    assert (found["S1"].agreement, found["S1"].votes) == ("agreed", 3)  # 5 == "5.00"
    assert (found["S2"].agreement, found["S2"].votes) == ("majority", 2)
    assert [d.run for d in found["S2"].dissent] == [2]
    assert (found["S3"].agreement, found["S3"].votes) == ("disagree", 1)
    assert found["S3"].to_be == {"pay": 1}  # the canonical run's
    assert [d.run for d in found["S3"].dissent] == [1, 2]


def test_a_failed_call_counts_as_not_run() -> None:
    runs = [
        run(("S1", {"pay": 5})),
        run(("S1", None), ok=False),
        run(("S1", {"pay": 5})),
    ]
    (cell,) = cells.cells(runs, {"code": 0})
    assert (cell.ran, cell.votes, cell.agreement) == (2, 2, "majority")


def test_canonical_prefers_the_majority_then_a_run_that_passed() -> None:
    runs = [
        run(("S1", {"pay": 9}), ("S2", {"pay": 9})),
        run(("S1", {"pay": 5}), ("S2", {"pay": 7}), ok=False),
        run(("S1", {"pay": 5}), ("S2", {"pay": 7})),
    ]
    assert cells.canonical(runs) == 2  # ties with 1 on matches; 1 failed a check
    assert cells.canonical([run(("S1", None))]) is None


def test_a_majority_cell_shows_the_majority_with_the_canonical_in_dissent() -> None:
    runs = [
        run(("S1", {"pay": 9}), ("S2", {"pay": 1})),  # the canonical run, below
        run(("S1", {"pay": 5}), ("S2", {"pay": 1})),
        run(("S1", {"pay": 5}), ("S2", {"pay": 1})),
    ]
    (s1, s2) = cells.cells(runs, {"code": 0})
    assert (s1.agreement, s1.to_be) == ("majority", {"pay": 5})
    assert [(d.run, d.to_be) for d in s1.dissent] == [(0, {"pay": 9})]
    assert (s2.agreement, s2.dissent) == ("agreed", [])
    failed = [run(("S1", None), ok=False), runs[1], runs[2]]
    cell = cells.cells(failed, {"code": 0})[0]
    assert (cell.to_be, cell.ran) == ({"pay": 5}, 2)  # the canonical run failed it


def test_a_refused_run_never_votes_or_sets_the_canonical_run() -> None:
    refused = run(("S1", {"pay": 9}), ("S2", {"pay": 7}))
    gone = [c.model_copy(update={"refused": True}) for c in refused.cells]
    refused = refused.model_copy(update={"cells": gone})
    ran = [
        run(("S1", {"pay": 5}), ("S2", {"pay": 7})),
        run(("S1", {"pay": 6}), ("S2", {"pay": 7})),
    ]
    runs = [refused, *ran]
    assert cells.canonical(runs) == 1  # the refused run would tie on S2's majority
    assert cells.canonical([refused]) is None
    found = {c.scenario: c for c in cells.cells(runs, {"code": 1})}
    assert (found["S2"].agreement, found["S2"].votes, found["S2"].ran) == (
        "majority",
        2,
        2,
    )
    assert all(d.run != 0 for c in found.values() for d in c.dissent)


def test_a_claim_holds_when_most_runs_change_their_own_output() -> None:
    base: list[Outputs] = [{"pay": 5}, {"pay": 5}, {"pay": 8}]
    assert cells.changes(base, [{"pay": 8}, {"pay": 8}, {"pay": 8}])  # 2 of 3 moved
    assert not cells.changes(base, [{"pay": 5}, {"pay": 8}, {"pay": 8}])  # 1 of 3
    assert not cells.changes([], [])


def test_structure_is_agreed_or_names_what_differed() -> None:
    kinds = {"deal.tier": "column", "Payout.Tier": "line item"}
    assert cells.structure([set(), set()], kinds) == (None, None)
    assert cells.structure([{"deal.tier"}] * 3, kinds) == ("agreed", None)
    assert cells.structure(
        [{"deal.tier"}, set(), {"deal.tier", "Payout.Tier"}], kinds
    ) == (
        "disagree",
        "line item Payout.Tier: read by run 3; column deal.tier: read by run 1, 3",
    )
