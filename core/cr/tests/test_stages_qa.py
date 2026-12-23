"""QA for the Timeline's stages and totals on edge cases: a CR in its first
status, passes under a second in a row, overlapping steps, a running simulation, a
cancelled, an archived and a superseded CR, waits spanning days, timezone offsets.
The totals always add up: elapsed = model + waiting + other, within rounding."""

from collections.abc import Sequence
from datetime import timedelta, timezone
from itertools import pairwise

import pytest

from core.cr.stages import stages, totals
from core.cr.step_schemas import StageSpan, TimelineStep, Totals
from core.cr.tests.fixture import CR, SOFIA, bundle
from core.cr.tests.test_stages import LIFE, moved, step, t
from core.cr.tests.test_steps import run
from core.db.cr_rows import AgentRunRow, EventRow

IST = timezone(timedelta(hours=5, minutes=30))
EPS = 1e-6


def _runs_for(steps: Sequence[TimelineStep]) -> list[AgentRunRow]:
    """One timed call per step, over the step's whole window."""
    out: list[AgentRunRow] = []
    for s in steps:
        r = run(0, s.agent, "workhorse", 1).model_copy(
            update={"started_at": s.at, "ended_at": s.ended_at, "timed": s.timed}
        )
        out.append(r)
    return out


def _adds_up(got: Totals) -> None:
    unclamped = got.elapsed_seconds - got.model_seconds - got.waiting_seconds
    assert unclamped >= -EPS, got  # never more model and waiting than elapsed
    total = got.model_seconds + got.waiting_seconds + got.other_seconds
    assert abs(got.elapsed_seconds - total) < EPS, got


def _life(
    events: list[EventRow], steps: list[TimelineStep], now_s: float, **cr: object
) -> tuple[list[StageSpan], Totals]:
    b = bundle(cr=CR.model_copy(update=cr), events=events, questions=[], answers={})
    spans = stages(b, steps, t(now_s))
    return spans, totals(spans, steps, _runs_for(steps), t(now_s), admin=False)


def _tiles(spans: Sequence[StageSpan], now_s: float) -> None:
    for a, b in pairwise(spans):
        assert a.ended_at == b.started_at  # no gap, no overlap
    assert spans[-1].ended_at is None or spans[-1].seconds == 0
    del now_s


def test_a_cr_still_in_its_first_status() -> None:
    spans, got = _life([moved(1, 0, "received")], [], 30, status="received")
    assert [(s.status, s.ended_at, s.seconds, s.waiting_on) for s in spans] == [
        ("received", None, 30, None)
    ]
    assert (got.elapsed_seconds, got.model_seconds, got.waiting_seconds) == (30, 0, 0)
    _adds_up(got)
    running, got = _life([moved(1, 0, "received")], [step(1, None)], 30)
    assert running[0].work_seconds == 29  # the read is still running: up to now
    _adds_up(got)


def test_no_status_yet_is_no_stage_and_zero_totals() -> None:
    spans, got = _life([], [], 30)
    assert spans == []
    assert (got.elapsed_seconds, got.other_seconds) == (0, 0)


def test_passes_under_a_second_in_a_row_fold_and_the_last_never_does() -> None:
    events = [
        moved(1, 0, "received"),
        moved(2, 0.2, "understanding"),
        moved(3, 0.4, "needs_clarification"),
        moved(4, 0.6, "awaiting_answers"),  # held 59.4 s
        moved(5, 60, "ready_to_explore"),
        moved(6, 60.999, "exploring"),  # ready_to_explore held 0.999 s: folds
        moved(7, 61.999, "impact_mapped"),  # exploring held exactly 1 s: kept
        moved(8, 62.5, "risk_assessed"),  # impact_mapped 0.501 s folds into the last
    ]
    spans, got = _life(events, [], 62.6)
    assert [(s.status, s.via) for s in spans] == [
        ("awaiting_answers", ["received", "understanding", "needs_clarification"]),
        ("exploring", ["ready_to_explore"]),
        ("risk_assessed", ["impact_mapped"]),  # the last: never folded itself
    ]
    assert spans[0].started_at == t(0)
    assert sum(s.seconds for s in spans) == pytest.approx(62.6)
    _tiles(spans, 62.6)
    _adds_up(got)


def test_overlapping_steps_count_once_in_work_and_in_model_time() -> None:
    steps = [step(100, 150), step(120, 140), step(130, 170)]
    spans, got = _life(LIFE, steps, 1000)
    exploring = next(s for s in spans if s.status == "exploring")
    assert exploring.work_seconds == 60  # 100..160 of the union 100..170
    assert got.model_seconds == 70
    _adds_up(got)


def test_a_running_simulation_counts_to_now_and_adds_up() -> None:
    steps = [step(0, 30), step(170, None, outcome=None, agent="PROTOLAB")]
    spans, got = _life(LIFE, steps, 1000)
    review = spans[-1]
    assert review.work_seconds == 830
    assert review.wait_seconds == 10
    _adds_up(got)


def test_a_cancelled_cr_waits_on_a_retry_by_its_requester() -> None:
    events = [*LIFE[:5], moved(9, 130, "on_hold")]
    spans, got = _life(events, [step(100.05, 130, outcome="error")], 400)
    hold = spans[-1]
    assert hold.status == "on_hold"
    assert hold.waiting_on is not None
    assert hold.waiting_on.kind == "retry"
    assert [p.id for p in hold.waiting_on.people] == [SOFIA.id]
    assert hold.wait_seconds == 270
    _adds_up(got)


def test_an_archived_cr_reads_as_its_status_did() -> None:
    """Archive is a flag, not a status: the stage keeps its clock, and its current
    stage names no wait: the web says "archived"."""
    spans, got = _life(LIFE, [], 5000)
    archived, still = _life(LIFE, [], 5000, archived_at=t(200))
    assert [s.seconds for s in archived] == [s.seconds for s in spans]
    assert (archived[-1].archived, archived[-1].waiting_on) == (True, None)
    assert not any(s.archived for s in archived[:-1])
    assert (spans[-1].archived, spans[-1].waiting_on is not None) == (False, True)
    _adds_up(still)
    _adds_up(got)


def test_a_superseded_parent_stops_the_clock_at_the_follow_ups_close() -> None:
    events = [
        *LIFE,
        moved(9, 400, "awaiting_approvals"),
        moved(10, 900, "approved_for_dev"),
        moved(11, 86_400 * 3, "superseded"),  # replaced by its follow-up 3 days on
    ]
    spans, got = _life(events, [step(170, 300)], 86_400 * 5, status="superseded")
    assert spans[-1].status == "superseded"
    assert spans[-1].ended_at == t(86_400 * 3)
    # approved for development ends the open clock
    assert (got.elapsed_seconds, got.closed_at) == (900, t(900))
    approved = next(s for s in spans if s.status == "approved_for_dev")
    assert approved.wait_seconds == 0  # not a wait on people
    _adds_up(got)


def test_a_reopened_cr_tiles_on() -> None:
    events = [*LIFE, moved(9, 300, "reopened"), moved(10, 300.5, "understanding")]
    spans, got = _life(events, [step(301, 340)], 600)
    assert [s.status for s in spans][-2:] == ["in_business_review", "understanding"]
    assert spans[-1].via == ["reopened"]
    _tiles(spans, 600)
    _adds_up(got)


def test_waits_spanning_days() -> None:
    day = 86_400.0
    events = [
        moved(1, 0, "received"),
        moved(2, 1, "understanding"),
        moved(3, 40, "awaiting_answers"),
        moved(4, 40 + 3 * day, "ready_to_explore"),
        moved(5, 41 + 3 * day, "exploring"),
        moved(6, 100 + 3 * day, "in_business_review"),
    ]
    spans, got = _life(
        events, [step(1, 40), step(41 + 3 * day, 100 + 3 * day)], 9 * day
    )
    waits = {s.status: s.wait_seconds for s in spans}
    assert waits["awaiting_answers"] == 3 * day
    assert waits["in_business_review"] == 6 * day - 100
    _adds_up(got)


def test_timezone_offsets_never_move_a_figure() -> None:
    def ist(e: EventRow) -> EventRow:
        return e.model_copy(update={"at": e.at.astimezone(IST)})

    def ist_step(s: TimelineStep) -> TimelineStep:
        end = s.ended_at.astimezone(IST) if s.ended_at else None
        return s.model_copy(update={"at": s.at.astimezone(IST), "ended_at": end})

    steps = [step(0, 30), step(110, 150), step(170, 200, outcome="error")]
    utc_spans, utc = _life(LIFE, steps, 1000)
    ist_spans, there = _life([ist(e) for e in LIFE], [ist_step(s) for s in steps], 1000)
    figures = [
        (s.status, s.seconds, s.work_seconds, s.wait_seconds, s.stopped_seconds)
        for s in utc_spans
    ]
    assert figures == [
        (s.status, s.seconds, s.work_seconds, s.wait_seconds, s.stopped_seconds)
        for s in ist_spans
    ]
    assert utc == there
    # a stage crossing midnight IST and UTC counts its seconds, not its days
    late = t(0).replace(hour=18, minute=29, second=50)  # 23:59:50 IST
    shift = (late - t(0)).total_seconds()
    moved_life = [
        e.model_copy(update={"at": e.at + timedelta(seconds=shift)}) for e in LIFE
    ]
    crossing, _ = _life(moved_life, [], 1000 + shift)
    assert [s.seconds for s in crossing] == [s.seconds for s in utc_spans]


def test_overlapping_failed_steps_count_their_stopped_time_once() -> None:
    a = step(110, 130, outcome="error")
    b = step(120, 140, outcome="error", agent="PROTOLAB")
    spans, got = _life(LIFE, [a, b], 1000)
    exploring = next(s for s in spans if s.status == "exploring")
    assert exploring.stopped_seconds == 20  # 140..160, once
    assert exploring.wait_seconds <= exploring.seconds - exploring.work_seconds
    _adds_up(got)


def test_a_step_that_runs_past_the_close_is_cut_at_the_close() -> None:
    events = [*LIFE[:5], moved(9, 130, "withdrawn")]
    _, got = _life(
        events,
        [step(110, None, outcome=None, agent="PROTOLAB")],
        1000,
        status="withdrawn",
    )
    assert got.elapsed_seconds == 130
    _adds_up(got)
