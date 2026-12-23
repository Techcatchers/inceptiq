"""Check 5 drops claims, never a scenario that shows the change (PROTOLAB 0.6.1,
CR-1062's SIM-0036: five of eight scenarios went, and none left showed what moved). A
scenario whose every claim failed stays, its claims emptied, when any run gave it
different figures today and after; one where nothing changes is dropped as before."""

from core.agents.protolab.schemas import Execution, Run, RunCell
from core.agents.protolab.tests.world import frame, frame_dict
from core.cr.prototype.matrix import dropped_claims, verified

SYSTEM = "code:acme/comp"


def _cell(scenario: str, today: int, after: int) -> RunCell:
    return RunCell(
        scenario=scenario,
        system=SYSTEM,
        as_is=Execution(outputs={"commission_cents": today}),
        to_be=Execution(outputs={"commission_cents": after}),
    )


def test_a_failed_claim_leaves_its_scenario_only_when_nothing_changes() -> None:
    scenarios = [s | {"exercises": ["D2"]} for s in frame_dict()["scenarios"]]
    f = frame(scenarios=scenarios)
    run = Run(
        model="workhorse",
        ok=True,
        code_hash="0" * 64,
        logic=[],
        cells=[
            _cell("S1", 1_800_000, 1_800_000),  # nothing changes: dropped
            _cell("S2", 600_000, 640_000),  # the change shows: kept, claim emptied
            _cell("S3", 1_350_000, 1_800_000),
        ],
    )
    kept, dropped = verified(f, [run], {})  # no alternative ran: every claim fails
    assert {s.id: s.exercises for s in kept} == {"S2": [], "S3": []}
    assert dropped == 3
    assert [d["scenario"] for d in dropped_claims(f, kept, [run], {})] == [
        "S1",
        "S2",
        "S3",
    ]  # every failed claim still reported


def test_a_refused_cell_shows_no_change() -> None:
    scenarios = [s | {"exercises": ["D2"]} for s in frame_dict()["scenarios"]]
    refused = _cell("S2", 600_000, 640_000).model_copy(update={"refused": True})
    run = Run(
        model="workhorse", ok=False, code_hash="0" * 64, logic=[], cells=[refused]
    )
    assert verified(frame(scenarios=scenarios), [run], {}) == ([], 3)


def test_only_the_picked_run_shows_the_change() -> None:
    """Two runs: a scenario moved only by the run the pick didn't choose is dropped,
    or it would read "unchanged" from the picked run."""
    scenarios = [s | {"exercises": ["D2"]} for s in frame_dict()["scenarios"]]
    f = frame(scenarios=scenarios)

    def run(after: int) -> Run:
        cells = [_cell("S2", 600_000, after)]
        return Run(
            model="workhorse", ok=True, code_hash="0" * 64, logic=[], cells=cells
        )

    picked, other = run(600_000), run(640_000)  # only the other run moves S2
    assert [s.id for s in verified(f, [picked, other], {})[0]] == ["S2"]
    assert verified(f, [picked, other], {}, only={SYSTEM: [0]})[0] == []
