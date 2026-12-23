"""A simulation that finished but didn't hold (SIM-0027's shape: 1 of 3 runs passed, no
cell agreed), as the CR loop shows it: the stage's row (Run again for the owner or an
admin, on Simulate a secondary beside the card's own; everyone else waits) and For
you's card, which explains and has no button."""

from core.agents.protolab.schemas import Run
from core.cr import views
from core.cr.run_state import run_of
from core.cr.stage_base import Ctx
from core.cr.stage_contract import unheld
from core.cr.tests.fixture import CR, LENA, SOFIA, bundle
from core.cr.tests.simulation_factory import FINGERPRINT, matrix, runs, simulation_row
from core.db.cr_rows import SimulationRow

REVIEW = CR.model_copy(
    update={"status": "in_business_review", "fingerprint": FINGERPRINT}
)


def _unheld() -> SimulationRow:
    """Two of three runs failed, and no cell has two runs agreeing."""
    one, two, three = runs()
    found: list[Run] = [
        one.model_copy(update={"ok": False}),
        two.model_copy(update={"ok": False}),
        three,
    ]
    m = matrix()
    cells = [
        c.model_copy(update={"agreement": "disagree", "votes": 1}) for c in m.cells
    ]
    return simulation_row(
        "CR-1042",
        FINGERPRINT,
        runs=[r.model_dump(mode="json") for r in found],
        cells=m.model_copy(update={"cells": cells}).model_dump(mode="json"),
    )


SIM = _unheld()
NOW = {"cr": REVIEW, "simulation": SIM, "newest": SIM}


def test_the_owner_runs_it_again_and_everyone_else_waits() -> None:
    b = bundle(**NOW)
    mine = unheld(Ctx(b, SOFIA.id, run_of(b, SOFIA.id), True, None))
    assert mine is not None
    assert (mine.step, mine.state, mine.mark, mine.label) == (
        "simulate",
        "action",
        "unheld",
        "The simulation didn't hold",
    )
    assert mine.detail == f"1 of 3 runs finished · {SIM.id}"
    assert mine.action is not None
    assert (
        mine.action.label,
        mine.action.kind,
        mine.action.tab,
        mine.action.primary,
    ) == (
        "Run again",
        "rerun_simulation",
        "simulate",
        True,
    )
    theirs = unheld(Ctx(b, LENA.id, run_of(b, LENA.id), False, None))
    assert theirs is not None
    assert (theirs.state, theirs.mark, theirs.action) == ("waiting", "waiting", None)
    assert theirs.label == "Waiting on Sofia to run the simulation again"


def test_no_row_once_it_holds_or_outside_review() -> None:
    held = simulation_row("CR-1042", FINGERPRINT)
    b = bundle(**(NOW | {"simulation": held, "newest": held}))
    assert unheld(Ctx(b, SOFIA.id, run_of(b, SOFIA.id), True, None)) is None
    later = bundle(
        **(NOW | {"cr": REVIEW.model_copy(update={"status": "approved_for_dev"})})
    )
    assert unheld(Ctx(later, SOFIA.id, run_of(later, SOFIA.id), True, None)) is None


def test_for_you_tells_the_owner_why_with_no_button() -> None:
    cards = views.for_you(bundle(**NOW), SOFIA.id).cards
    card = next(c for c in cards if c.kind == "unheld")
    assert (card.simulation_id, card.reason, card.finished, card.runs) == (
        SIM.id,
        "too_few_runs",
        1,
        3,
    )
    assert all(c.kind != "approve_behaviour" for c in cards)  # nothing to approve yet
    lena = views.for_you(bundle(**NOW), LENA.id).cards
    assert all(c.kind != "unheld" for c in lena)


def test_for_you_drops_the_card_once_protolab_runs_again() -> None:
    """A run in progress (CR-1061, 23 Nov) or a newer one that failed is the newest:
    the old verdict isn't shown beside it."""
    running = SIM.model_copy(
        update={"id": "SIM-0028", "outcome": None, "ended_at": None}
    )
    failed = running.model_copy(update={"outcome": "error", "ended_at": SIM.ended_at})
    for newest in (running, failed):
        cards = views.for_you(bundle(**(NOW | {"newest": newest})), SOFIA.id).cards
        assert all(c.kind != "unheld" for c in cards), newest.outcome
