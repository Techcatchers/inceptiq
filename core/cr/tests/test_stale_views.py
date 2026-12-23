"""ADR 0015 task 2's views without a database: the stale snapshot's stage row (the
owner's Run again, everyone else waits), For you's card first, the Contract page's
hold first in its waiting list, and Impact's "Changes what CR-1042 signed" card with
its case counts."""

import uuid

from pydantic import JsonValue

from core.cr import contract_view, coverage, signed_view, views
from core.cr.run_state import run_of
from core.cr.stage_base import Ctx
from core.cr.stage_contract import stale
from core.cr.tests.fixture import AISHA, SOFIA, bundle
from core.cr.tests.simulation_factory import AT, simulation_row
from core.cr.tests.test_coverage import ERP, REF, base, closed, own
from core.cr.tests.test_explore_units import row
from core.cr.tests.test_stage import contract
from core.db.cr_rows import SimulationRow

REVIEW = own(status="in_business_review")


def _sim(*held: coverage.Baseline) -> SimulationRow:
    """An ``ok`` simulation that read ``REF`` on the code system, holding ``held``."""
    cells: dict[str, JsonValue] = {
        "systems": [{"id": ERP, "sources": [{"ref": REF}]}],
        "cells": [],
    }
    baselines = [b.model_dump(mode="json") for b in held]
    return simulation_row("CR-2000", cells=cells, baselines=baselines)


LATE = closed("CR-1050", days=3)
NOW = {"cr": REVIEW, "closed": [LATE], "simulation": _sim(base("CR-1042"))}


def _ctx(caller: uuid.UUID, *, steer: bool, **changes: object) -> Ctx:
    b = bundle(**(NOW | changes))
    return Ctx(b, caller, run_of(b, caller), steer, None)


def test_the_owner_runs_protolab_again_and_everyone_else_waits() -> None:
    mine = stale(_ctx(SOFIA.id, steer=True))
    assert mine is not None
    assert (mine.step, mine.state, mine.agent) == ("simulate", "action", "PROTOLAB")
    assert mine.label == "CR-1050 was approved since you simulated"
    assert mine.detail == "Run again to include its cases · Approve waits until then"
    assert mine.action is not None
    assert (mine.action.kind, mine.action.primary) == ("rerun_simulation", True)
    theirs = stale(_ctx(AISHA.id, steer=False))
    assert theirs is not None
    assert theirs.state == "waiting"
    assert theirs.label.startswith("Waiting on ")
    assert theirs.label.endswith(" to run PROTOLAB again")
    assert theirs.action is None


def test_no_stale_row_without_a_newer_close_or_outside_review() -> None:
    assert stale(_ctx(SOFIA.id, steer=True, closed=[])) is None
    approved = own(status="approved_for_dev")
    assert stale(_ctx(SOFIA.id, steer=True, cr=approved)) is None


def test_for_you_leads_with_the_stale_card_for_the_owner() -> None:
    found = views.for_you(bundle(**NOW), SOFIA.id)
    first = found.cards[0]
    assert first.kind == "stale_snapshot"
    assert first.yours
    assert [b.cr for b in first.baselines] == ["CR-1050"]
    assert first.owner.id == SOFIA.id
    plain = views.for_you(bundle(**(NOW | {"closed": []})), SOFIA.id)
    assert all(c.kind != "stale_snapshot" for c in plain.cards)


def test_the_hold_comes_first_in_what_the_contract_waits_on() -> None:
    b = bundle(**NOW)
    live = contract(cr_id="CR-2000")
    waiting = contract_view.waiting_on(b, live, [])
    hold = waiting[0]
    assert hold.label.startswith("CR-1050 was approved since you simulated")
    assert (hold.department, hold.person) == (None, None)  # how the web knows the hold
    assert [p.id for p in hold.people] == [SOFIA.id]  # the owner runs PROTOLAB again
    assert all(
        not w.label.startswith("CR-")
        for w in contract_view.waiting_on(bundle(**(NOW | {"closed": []})), live, [])
    )


def test_impact_lists_each_signed_version_with_its_cases() -> None:
    read_only = base("CR-1042").model_copy(update={"system": "code:hr", "refs": []})
    explored = row(
        1, baselines=[b.model_dump(mode="json") for b in (base("CR-1042"), read_only)]
    )
    before = signed_view.signed(bundle(explorations=[explored]))
    assert [(c.cr, [s.system for s in c.systems]) for c in before] == [
        ("CR-1042", [ERP, "code:hr"])
    ]
    assert [s.cases for s in before[0].systems] == [None, None]  # not simulated yet
    assert before[0].systems[0].roles == []  # no closed version holds it here
    cite = before[0].systems[0].cites[0]
    assert (cite.ref, cite.name, cite.where) == (REF, "compute", "erp/commission.py")
    ran = _sim(base("CR-1042"))
    after = signed_view.signed(bundle(explorations=[explored], simulation=ran))
    assert [s.cases for s in after[0].systems] == [0, 0]  # no case inherited yet
    assert after[0].cases == 0  # the server's total
    planning = signed_view.cite("IQ Comp Plan / CALC Commission / Comm %")
    assert (planning.name, planning.where) == (
        "Comm %",
        "IQ Comp Plan / CALC Commission",
    )


def test_stale_holds_only_in_review_or_sign_off_and_never_archived() -> None:
    assert [b.cr for b in signed_view.stale(bundle(**NOW))] == ["CR-1050"]
    for cr in (
        own(status="awaiting_answers"),
        own(status="approved_for_dev"),
        REVIEW.model_copy(update={"archived_at": AT, "archived_by": SOFIA.id}),
    ):
        assert signed_view.stale(bundle(**(NOW | {"cr": cr}))) == []


def test_a_version_closed_since_the_run_has_no_count_yet() -> None:
    late = closed("CR-1050", days=3)
    explored = row(1, baselines=[base("CR-1050").model_dump(mode="json")])
    found = signed_view.signed(
        bundle(cr=REVIEW, closed=[late], explorations=[explored], simulation=_sim())
    )
    assert [(c.cr, c.cases, [s.cases for s in c.systems]) for c in found] == [
        ("CR-1050", None, [None])  # Run again includes it: not "only reads it"
    ]
