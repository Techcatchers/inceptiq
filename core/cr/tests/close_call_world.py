"""The close call's integration world (ADR 0012 §12.8): a CR in business review on the
scratch Postgres, two-run outcomes built from k = 3 runs (two of them, the picks set by
hand, so a test chooses each run's code) with the stand-in sandbox, and the job's three
steps.

    cr                     the fixture: a CR in business review at ``FP``
    two_run(patch, ...)    an ``ok`` two-run Outcome, the code a close call
    finish(cr, done, ...)  start, the model-free re-run when allowed, finish
    answer(cr, key, body)  the requester answers the CR's question on ``key``
"""

from dataclasses import replace
from typing import Any, cast

import pytest

from core.agents.protolab.pick import Pick
from core.agents.protolab.tests.world import (
    GROSS_TO_BE,
    INPUTS,
    SYSTEM,
    TO_BE,
    frame,
    frame_dict,
)
from core.agents.testing import scripted_by_alias
from core.cr import answers
from core.cr.prototype import close_call, reuse, store
from core.cr.prototype import matrix as sim_matrix
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome
from core.cr.schemas import AnswerIn
from core.cr.tests.test_prototype_pipeline import (
    FakeSandbox,
    gross,
    replies,
    simulate,
    to_be,
)
from core.db import session_scope
from core.db.cr_rows import CrRow, QuestionRow
from core.db.repos import crs, profile, questions, simulations

FP = "f" * 64
CODE = SYSTEM.ref.id
KEY = close_call.key(CODE)
GROSS_AGAIN = GROSS_TO_BE + "# written again\n"
"""Run 2's reading in other code: a full re-run's, with the same figures."""
ODD = TO_BE + "# a third reading\n"
"""A reading neither earlier run had: the commission on twice the amount."""
ASSUMED_RATE = {"name": "rate", "value": 0.08, "source": {"assumed": [0.08, 0.1]}}
"""The frame assumes the rate, which every to-be reads: a guess (§5)."""


def _odd(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return to_be({**record, "amount_cents": 2 * record["amount_cents"]}, params)


@pytest.fixture
async def cr(engine_on: None) -> CrRow:
    del engine_on
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        found = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=project.id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals, net of customer credits.",
            status="in_business_review",
            idempotency_key=None,
        )
        return await crs.update_cr(session, found.id, fingerprint=FP)


async def two_run(
    patch: pytest.MonkeyPatch,
    *,
    guessing: bool = False,
    one: str = TO_BE,
    two: str = GROSS_TO_BE,
) -> Outcome:
    """Run 1 on ``one``, Run 2 on ``two`` (net and gross by default); the code a close
    call, provisional on Run 1, as step 3's pick would store it. ``guessing``: the
    frame assumes the rate."""
    box = FakeSandbox()
    box.programs |= {GROSS_AGAIN: gross, ODD: _odd}
    params = [ASSUMED_RATE, *frame_dict()["params"][1:]]
    framed = frame(params=params).model_dump_json() if guessing else None
    with scripted_by_alias(patch, replies(one, two, TO_BE, frame_json=framed)):
        done = await simulate(Read(INPUTS, ["acme/comp"]), box, two=False)
    assert done.outcome == "ok", done.error_kind
    assert done.frame is not None
    runs = done.runs[:2]
    picks = [Pick(system=CODE, run=0, verdict="close_call", by="code")]
    built = sim_matrix.matrix(INPUTS, done.frame, runs, {CODE: 0}, 0, [])
    return replace(
        done,
        runs=runs,
        matrix=reuse.marked(runs, picks, built, done.frame.outputs),
        canonical=None,
        picks={CODE: 0},
        pick_rows=picks,
        ledger=[],
        swept=[r for r in done.swept if r["run"] < len(runs)],
    )


async def finish(
    cr: CrRow, done: Outcome, patch: pytest.MonkeyPatch, fp: str = FP
) -> store.Finished:
    """The job's three steps, the model-free re-run when ``start`` allows it."""
    started = await store.start(cr.id, fp)
    assert started is not None
    if started.prior is not None:
        assert started.lite is not None
        box = cast("Any", FakeSandbox())
        with scripted_by_alias(patch, {}) as called:
            done = await reuse.rerun(
                started.prior, started.kept, started.lite, box, started.answered
            )
        assert called == []  # no model call
    return await store.finish(started, done)


async def state(cr: CrRow) -> tuple[CrRow, dict[str, QuestionRow], list[Pick]]:
    async with session_scope() as session:
        found = await crs.get_cr(session, cr.id)
        asked = {q.key: q for q in await questions.list_questions(session, cr.id)}
        row = await simulations.latest_ok(session, cr.id)
    assert found is not None
    assert row is not None
    assert row.picks is not None
    return found, asked, [Pick.model_validate(p) for p in row.picks]


async def back_to_review(cr: CrRow) -> None:
    """Stand in for explore: the CR is back in business review."""
    async with session_scope() as session:
        await crs.update_cr(session, cr.id, status="in_business_review")


async def answer(cr: CrRow, key: str, body: AnswerIn) -> CrRow:
    async with session_scope() as session:
        people = await profile.list_people(session, cr.org_id)
        owner = next(p for p in people if p.id == cr.owner_id)
        q = next(
            q for q in await questions.list_questions(session, cr.id) if q.key == key
        )
        await answers.answer(session, owner, q.id, body)
        found = await crs.get_cr(session, cr.id)
    assert found is not None
    return found


async def reopened(cr: CrRow) -> list[str | None]:
    """The reasons the CR went back to waiting for answers, oldest first."""
    async with session_scope() as session:
        events = await crs.list_events(session, cr.id)
    return [
        e.reason
        for e in events
        if e.type == "status_changed" and e.to_status == "awaiting_answers"
    ]
