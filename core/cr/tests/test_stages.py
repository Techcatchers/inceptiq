"""The Timeline's stages and totals: spans from ``status_changed`` events, a
pass under a second folded into the next, work as the overlap with the steps and the
rest of a waiting span as wait, who it waits on, and the totals' union of windows."""

from datetime import datetime, timedelta

from core.cr.stages import stages, totals
from core.cr.step_schemas import TimelineStep
from core.cr.tests.fixture import AT, CR, DEPTS, LOGIQ, SOFIA, bundle, event, question
from core.cr.tests.test_steps import run
from core.db.cr_rows import EventRow


def t(s: float) -> datetime:
    return AT + timedelta(seconds=s)


def moved(eid: int, s: float, to: str) -> EventRow:
    return event(eid, "status_changed", LOGIQ, to_status=to, at=t(s))


def step(
    start: float,
    end: float | None,
    *,
    outcome: str | None = "ok",
    timed: bool = True,
    agent: str = "LOGIQ",
) -> TimelineStep:
    return TimelineStep(
        id=f"s{start}",
        at=t(start),
        agent=agent,
        label="LOGIQ read the request",
        ended_at=None if end is None else t(end),
        seconds=None if end is None else end - start,
        timed=timed,
        outcome=outcome,
        error_kind=None,
        refused=0,
        simulation_id=None,
        total_microusd=None,
        models=None,
    )


LIFE = [
    moved(1, 0, "received"),
    moved(2, 0.1, "understanding"),
    moved(3, 40, "awaiting_answers"),
    moved(4, 100, "ready_to_explore"),
    moved(5, 100.05, "exploring"),
    moved(6, 160, "impact_mapped"),
    moved(7, 160.01, "risk_assessed"),
    moved(8, 160.02, "in_business_review"),
]


def test_spans_tile_the_life_and_short_passes_fold_into_the_next() -> None:
    now = t(1000)
    spans = stages(bundle(events=LIFE, questions=[]), [step(0, 30)], now)
    assert [(s.status, s.via, s.started_at, s.ended_at) for s in spans] == [
        ("understanding", ["received"], t(0), t(40)),
        ("awaiting_answers", [], t(40), t(100)),
        ("exploring", ["ready_to_explore"], t(100), t(160)),
        ("in_business_review", ["impact_mapped", "risk_assessed"], t(160), None),
    ]
    assert [s.event_id for s in spans] == [2, 3, 5, 8]
    assert spans[-1].seconds == 840  # so far
    assert sum(s.seconds for s in spans) == 1000


def test_work_is_the_overlap_with_the_steps_and_waiting_spans_wait_the_rest() -> None:
    steps = [step(0, 30), step(20, 35), step(110, 150), step(170, 200)]
    spans = stages(bundle(events=LIFE, questions=[]), steps, t(1000))
    by = {s.status: s for s in spans}
    assert (by["understanding"].work_seconds, by["understanding"].wait_seconds) == (
        35,
        0,  # working, not waiting: the 5 s left are the queue's
    )
    assert by["awaiting_answers"].wait_seconds == 60
    assert by["exploring"].work_seconds == 40
    review = by["in_business_review"]
    assert (review.work_seconds, review.wait_seconds) == (30, 810)
    assert review.waiting_on is not None
    assert review.waiting_on.kind == "approval"
    assert [p.id for p in review.waiting_on.people] == [SOFIA.id]


def test_a_step_that_didnt_finish_waits_on_a_retry() -> None:
    failed = step(170, 200, outcome="error", agent="PROTOLAB")
    spans = stages(bundle(events=LIFE, questions=[]), [failed], t(1000))
    review = spans[-1]
    assert review.waiting_on is not None
    assert (review.waiting_on.kind, review.wait_seconds) == ("retry", 810)
    assert (review.stopped_seconds, review.stopped_after) == (800, failed.id)
    again = stages(
        bundle(events=LIFE, questions=[]), [failed, step(300, None)], t(1000)
    )
    assert again[-1].waiting_on is not None
    assert again[-1].waiting_on.kind == "approval"  # tried again: no longer stopped
    assert again[-1].stopped_seconds == 100  # CR-1065: stopped, then simulated again


def test_a_failed_read_outside_a_waiting_status_is_stopped_time() -> None:
    """LOGIQ's read failed in ``understanding``: the rest waits on a retry."""
    events = LIFE[:2]
    spans = stages(
        bundle(events=events, questions=[]), [step(1, 20, outcome="error")], t(100)
    )
    (understanding,) = [s for s in spans if s.status == "understanding"]
    assert understanding.waiting_on is not None
    assert understanding.waiting_on.kind == "retry"
    assert understanding.wait_seconds == understanding.stopped_seconds == 80


def test_answers_wait_on_the_questions_open_in_the_span() -> None:
    finance = question(1, "policy_by", "Finance", "asked", asked_at=t(39))
    mine = question(2, "credits", None, "asked", asked_at=t(39), routed_to=[SOFIA.id])
    late = question(3, "threshold", "Sales Ops", "asked", asked_at=t(500))
    events = [*LIFE[:3]]  # still waiting on answers now
    now_spans = stages(
        bundle(events=events, questions=[finance, mine], answers={}), [], t(90)
    )
    waiting = now_spans[-1].waiting_on
    assert waiting is not None
    assert waiting.kind == "answers"
    assert [d.name for d in waiting.departments] == ["Finance"]
    assert [p.id for p in waiting.people] == [SOFIA.id]
    past = stages(
        bundle(events=LIFE, questions=[finance, late], answers={}), [], t(1000)
    )
    left = next(s for s in past if s.status == "awaiting_answers").waiting_on
    assert left is not None
    assert [d.id for d in left.departments] == [DEPTS["Finance"].id]  # not the late one


def test_a_closed_request_stops_the_clock() -> None:
    closed = bundle(
        cr=CR.model_copy(update={"status": "withdrawn"}),
        events=[*LIFE[:3], moved(9, 70, "withdrawn")],
        questions=[],
    )
    spans = stages(closed, [], t(5000))
    assert (spans[-1].status, spans[-1].ended_at, spans[-1].seconds) == (
        "withdrawn",
        t(70),
        0,
    )
    assert totals(spans, [], [], t(5000), admin=False).elapsed_seconds == 70


def test_totals_add_the_union_of_calls_and_count_an_untimed_step_whole() -> None:
    spans = stages(bundle(events=LIFE, questions=[]), [], t(1000))
    parallel = {"started_at": t(0), "ended_at": t(30)}  # two calls at once: 30 s
    runs = [run(0, "LOGIQ", "workhorse", 5).model_copy(update=parallel) for _ in "ab"]
    untimed = step(200, 260, timed=False, agent="PROTOLAB")
    got = totals(spans, [untimed], runs, t(1000), admin=True)
    assert (got.elapsed_seconds, got.model_seconds) == (1000, 90)
    assert got.waiting_seconds == 60 + 840
    assert got.other_seconds == 1000 - 90 - 900
    assert got.microusd == 10
    assert totals(spans, [untimed], runs, t(1000), admin=False).microusd is None
