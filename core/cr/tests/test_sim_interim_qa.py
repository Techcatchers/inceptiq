"""QA for ADR 0012 §12.15 (show the runs while the evaluator scores), the parts the
first pass left: For you while it evaluates (test 4), a Run again evaluating beside an
earlier ``ok`` run, rows finished after an interim (the interim stays, nothing reads
it), k = 3 and ``reuse.rerun`` never calling ``on_runs``, row 10's count without the
inherited cases, and the data-safety guard that only the phase reader takes the
interim. Offline; the job's database side is ``test_sim_interim_qa_db``."""

import ast
import inspect
import pathlib
from typing import Any, cast

import pytest

from core.agents.protolab.tests.world import INPUTS
from core.cr import approval, sim_phase, sim_view, simulate, stage_words, views
from core.cr.for_you import ApproveBehaviourCard, QuestionCard, SignCard
from core.cr.prototype import reuse
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.stage import stage_of
from core.cr.tests.fixture import SOFIA
from core.cr.tests.simulation_factory import matrix, simulation_row
from core.cr.tests.test_prototype_pipeline import TO_BE, FakeSandbox, replies
from core.cr.tests.test_sim_interim import (
    _evaluating,  # pyright: ignore[reportPrivateUsage]
)
from core.cr.tests.test_stage import make
from core.cr.tests.test_two_runs import scripted_by_alias
from core.db.cr_rows import SimulationRow

ROOT = pathlib.Path(__file__).resolve().parents[3]


def _owner_cards(
    *, newest: SimulationRow, simulation: SimulationRow | None
) -> list[object]:
    b = make("in_business_review", newest=newest, simulation=simulation)
    return list(views.for_you(b, SOFIA.id).cards)


def test_for_you_offers_nothing_to_approve_or_sign_while_a_first_run_evaluates() -> (
    None
):
    cards = _owner_cards(newest=_evaluating(), simulation=None)
    assert not [c for c in cards if isinstance(c, ApproveBehaviourCard | SignCard)]
    assert not [c for c in cards if isinstance(c, QuestionCard)]  # no close call


def test_for_you_offers_no_approve_card_while_run_again_evaluates() -> None:
    earlier = simulation_row(guessed=[])
    cards = _owner_cards(newest=_evaluating(id="SIM-0002"), simulation=earlier)
    assert not [c for c in cards if isinstance(c, ApproveBehaviourCard)]


def test_for_you_offers_the_approve_card_once_the_run_is_ok() -> None:
    """The control for QA-1: the same bundle, finished, has the card."""
    ready = simulation_row(guessed=[])
    cards = _owner_cards(newest=ready, simulation=ready)
    assert [c for c in cards if isinstance(c, ApproveBehaviourCard)]


def test_the_stage_offers_no_approve_while_run_again_evaluates() -> None:
    earlier = simulation_row(guessed=[])
    bundle = make(
        "in_business_review", newest=_evaluating(id="SIM-0002"), simulation=earlier
    )
    assert simulate.approvable(bundle) is None
    got = stage_of(bundle, SOFIA.id)
    assert (got.step, got.label, got.action) == (
        "simulate",
        "PROTOLAB is evaluating which run to pick",
        None,
    )


def test_approves_409_words_follow_the_phase() -> None:
    assert approval.still_open(_evaluating()) == (
        "PROTOLAB is still evaluating which run to pick"
    )
    running = simulation_row(outcome=None, ended_at=None)
    assert approval.still_open(running) == "PROTOLAB is still simulating"


def _finished_after_interim(outcome: str, **changes: Any) -> Any:
    """A row the finish closed: its interim stays as written (§12.15 c), here with a
    cell the real columns don't have, so a reader of the interim would show."""
    view = dict(cast("dict[str, Any]", _evaluating().interim))
    cells = matrix().model_dump(mode="json")
    cells["cells"] = cells["cells"][:1]
    view["cells"] = cells
    return simulation_row(outcome=outcome, interim=view, **changes)


def test_a_finished_row_reads_done_and_never_its_interim() -> None:
    row = _finished_after_interim("ok")
    assert sim_phase.phase(row) == "done"
    assert sim_phase.as_shown(row) is row
    out = sim_view.simulation_out(row)
    assert (out.state, out.phase) == ("ok", "done")
    assert len(out.cells) == len(matrix().cells) > 1  # the real cells, not the one


def test_a_row_cancelled_mid_evaluation_reads_done_with_no_provisional_view() -> None:
    row = _finished_after_interim(
        "error",
        error_kind="cancelled",
        frame=None,
        cells=None,
        runs=[],
        records=[],
        canonical=None,
    )
    out = sim_view.simulation_out(row)
    assert (out.state, out.phase, out.error_kind) == ("error", "done", "cancelled")
    assert out.cells == []  # the interim's cell is never shown on a closed row


def test_an_old_row_with_no_interim_reads_its_phase_from_the_outcome() -> None:
    old = simulation_row(interim=None)
    assert sim_view.simulation_out(old).phase == "done"
    assert sim_view.simulation_out(simulation_row(outcome=None)).phase == "running"


def test_row_10_counts_as_the_run_summary_does() -> None:
    """The review, 25 Nov: one rule on both sides, the summary's
    (``matrix_counts``): agreed of ``cells - single``, inherited cases included."""
    m = matrix()
    first = m.cells[0]
    inherited = first.model_copy(
        update={"scenario": "I-01", "agreement": "disagree", "votes": 1}
    )
    alone = first.model_copy(update={"scenario": "S9", "agreement": "single"})
    shown = m.model_copy(update={"cells": [*m.cells, inherited, alone]})
    view = dict(cast("dict[str, Any]", _evaluating().interim))
    view["cells"] = shown.model_dump(mode="json")
    agreed = sum(c.agreement in sim_view.AGREE for c in shown.cells)
    both = len(shown.cells) - 1  # the single cell isn't counted
    words = stage_words.evaluating(_evaluating(interim=view))
    assert words == f"Both runs finished · they agree on {agreed} of {both} results"


def test_row_10_with_no_cells_yet_counts_none() -> None:
    view = dict(cast("dict[str, Any]", _evaluating().interim))
    view["cells"] = None
    assert stage_words.evaluating(_evaluating(interim=view)) == (
        "Both runs finished · they agree on 0 of 0 results"
    )


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_k3_never_calls_on_runs(
    monkeypatch: pytest.MonkeyPatch, anyio_backend: str
) -> None:
    del anyio_backend
    fired: list[Outcome] = []

    async def on_runs(provisional: Outcome) -> None:
        fired.append(provisional)

    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        done = await simulate_inputs(
            Read(INPUTS, ["acme/comp"]),
            cast("Any", FakeSandbox()),
            "t" * 32,
            two=False,
            on_runs=on_runs,
        )
    assert done.outcome == "ok"
    assert fired == []


def test_reuse_rerun_has_no_on_runs_path() -> None:
    """Keep's re-run (no model) never writes an interim: it takes no callback."""
    assert "on_runs" not in inspect.signature(reuse.rerun).parameters
    source = inspect.getsource(reuse)
    assert "store_interim" not in source
    assert "on_runs" not in source


def _calls_to(path: pathlib.Path, name: str) -> list[ast.Call]:
    tree = ast.parse(path.read_text())
    return [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and getattr(n.func, "id", getattr(n.func, "attr", None)) == name
    ]


def test_the_eval_passes_no_on_runs() -> None:
    calls = _calls_to(ROOT / "evals" / "protolab" / "run.py", "simulate_inputs")
    assert calls
    assert all(k.arg != "on_runs" for c in calls for k in c.keywords)


READERS = {
    "core/cr/sim_phase.py",  # the one reader (phase, as_shown)
    "core/cr/stage_words.py",  # row 10's count, over the interim's cells
    "core/cr/prototype/store_interim.py",  # the writer
    "core/db/repos/simulations.py",  # the column's write
    "core/db/sim_models.py",
    "core/db/cr_rows.py",
}


def test_only_the_phase_reader_and_row_10_read_the_interim() -> None:
    """Data safety (§12.15 m): nothing else takes ``.interim``, so no prompt, log or
    other reader can carry the provisional view (``core/agents`` builds the prompts;
    ``EvalInput`` reads the runs in memory)."""
    found: set[str] = set()
    for base in ("core", "evals", "plugins"):
        for path in (ROOT / base).rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if "/tests/" in rel or "/migrations/" in rel:
                continue
            tree = ast.parse(path.read_text())
            if any(
                (isinstance(n, ast.Attribute) and n.attr == "interim")
                or (isinstance(n, ast.Constant) and n.value == "interim")
                for n in ast.walk(tree)
            ):
                found.add(rel)
    assert found <= READERS, found - READERS
    assert not [f for f in found if f.startswith("core/agents/")]
