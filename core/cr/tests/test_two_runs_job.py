"""ADR 0012 §12's two runs through the simulate job (behind ``agent.TWO_RUNS``) on the
scratch Postgres, the test Redis and the real sandbox container, with the model scripted
per alias and prompt: the row keeps ``cases``, ``evaluation`` and ``picks``, never
``canonical``."""

import pytest

from core.agents.protolab import agent
from core.agents.protolab.eval_schemas import StoredEvaluation
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Run
from core.agents.protolab.tests.world import GROSS_TO_BE, SYSTEM
from core.cr import prototype, sim_view
from core.cr.tests.test_prototype_job import FP, World, box, compose, world
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db import session_scope
from core.db.repos import simulations

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_two_runs_store_their_cases_picks_and_ledger(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0012 §12 behind the switch, in the real sandbox: Run 2's case runs on both
    programs, the row keeps ``cases`` and ``picks`` and no ``canonical``, and each
    run's ``agent_run`` follows the frame's, then the cases call's and the evaluator's
    two orders'."""
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
    assert row is not None
    assert (row.outcome, row.canonical, len(row.agent_run_ids)) == ("ok", None, 6)
    assert row.picks == [
        {
            "system": SYSTEM.ref.id,
            "run": 0,
            "verdict": "agree",
            "by": "code",  # equal totals: code's choice
            "substance": [12.0, 12.0],
            "total": [16.0, 16.0],  # no draft: four sections
            "question_id": None,
            "left_out": False,
            "read_again": False,
        }
    ]
    assert row.cases is not None
    assert row.cases["run"] == 2
    assert row.evaluation is not None
    stored = StoredEvaluation.model_validate(row.evaluation)
    assert (stored.alias, stored.failed) == ("evaluator", None)
    assert all(o is not None for o in stored.orders)
    runs = [Run.model_validate(r) for r in row.runs]
    assert [r.agent_run_id for r in runs] == row.agent_run_ids[1:3]
    shown = sim_view.simulation_out(row)
    assert shown.evaluation is not None
    assert (shown.evaluation.state, shown.evaluation.failed) == ("ok", None)
    by = {s.id: s.by for s in shown.scenarios}
    # S3 stays since 0.6.1's check 5: its claim fails, but its figures change
    assert by == {"S1": "run1", "S2": "run1", "S3": "run1", "R2-01": "run2"}
    assert {(c.scenario, c.agreement, c.picked) for c in shown.cells} == {
        ("S1", "agree", 1),  # the API's runs are 1-based
        ("S2", "agree", 1),
        ("S3", "agree", 1),
        ("R2-01", "agree", 1),
    }


async def test_runs_that_differ_are_a_close_call_not_an_error(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``test_k_run_disagreement_is_recorded_not_an_error`` at two runs: Run 2 pays on
    the gross amount and the evaluator scores both the same, so the system is a close
    call on Run 1, Run 2's figures in ``dissent``."""
    with scripted(monkeypatch, two_replies(run2=GROSS_TO_BE)):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    assert (row.outcome, row.canonical) == ("ok", None)
    assert row.picks is not None
    (stored,) = [Pick.model_validate(p) for p in row.picks]
    assert (stored.run, stored.verdict) == (0, "close_call")
    cells = {c.scenario: c for c in sim_view.simulation_out(row).cells}
    assert (cells["S2"].agreement, cells["S2"].picked) == ("close_call", 1)
    assert [(d.run, d.to_be) for d in cells["S2"].dissent] == [
        (2, {"commission_cents": 800_000})
    ]
