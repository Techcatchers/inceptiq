"""The change-request tables and repositories (ADR 0004 §2), against Postgres."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from core.db import ConflictError
from core.db.cr_rows import NewDecision, NewEvent, NewQuestion, NewRisk, RunResult
from core.db.repos import crs, decisions, profile, questions
from core.db.rows import Person, Project
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def setup(db: Sessions) -> tuple[uuid.UUID, Project, Person]:
    async with db() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        person = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        await session.commit()
    assert person is not None
    return org.id, project, person


async def new_cr(
    db: Sessions, org_id: uuid.UUID, project: Project, owner: Person, **extra: str
) -> str:
    async with db() as session:
        row = await crs.create_cr(
            session,
            org_id=org_id,
            project_id=project.id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals.",
            status="received",
            idempotency_key=extra.get("key"),
            cr_id=extra.get("cr_id"),
        )
        await session.commit()
    return row.id


async def test_cr_ids_come_from_the_sequence_and_skip_a_seeded_one(
    db: Sessions,
) -> None:
    org_id, project, owner = await setup(db)
    first = await new_cr(db, org_id, project, owner)
    number = int(first.removeprefix("CR-"))
    assert number >= 1044  # the sequence starts there; rolled-back tests use some
    seeded = await new_cr(db, org_id, project, owner, cr_id=f"CR-{number + 1}")
    second = await new_cr(db, org_id, project, owner)
    assert second == f"CR-{number + 2}"
    async with db() as session:
        listed = [cr.id for cr in await crs.list_crs(session, project.id)]
    assert set(listed) == {first, seeded, second}


async def test_one_cr_per_idempotency_key_in_a_project(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner, key="k-1")
    with pytest.raises(ConflictError):
        await new_cr(db, org_id, project, owner, key="k-1")
    async with db() as session:
        found = await crs.find_cr(session, project.id, "k-1")
    assert found is not None
    assert found.id == cr_id


@pytest.mark.parametrize(
    "statement",
    ["UPDATE event SET reason = 'x'", "DELETE FROM event", "TRUNCATE event CASCADE"],
)
async def test_events_are_insert_only(db: Sessions, statement: str) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        event = NewEvent(type="status_changed", actor="person:x", to_status="received")
        added = await crs.add_event(session, org_id, cr_id, event)
        assert added.id > 0
        with pytest.raises(DBAPIError, match="event is insert-only"):
            await session.execute(text(statement))


async def test_questions_answers_decisions_and_runs(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        seeded = await decisions.add_decision(
            session,
            org_id,
            NewDecision(
                key="finance.credits.reduce_basis",
                scope={},
                value="Customer credits reduce the basis",
                department_id=await department_named(session, org_id, "Finance"),
                decided_by=None,
            ),
            decision_id="D-0142",
        )
        fresh = await decisions.add_decision(
            session,
            org_id,
            NewDecision(
                key="comp.policy.by",
                scope={},
                value="close",
                department_id=await department_named(session, org_id, "Finance"),
                decided_by=owner.id,
                cr_id=cr_id,
            ),
        )
        assert seeded.id == "D-0142"
        assert int(fresh.id.removeprefix("D-")) >= 143
        await decisions.supersede(session, fresh.id, seeded.id)
        assert await decisions.keys(session, org_id) == [seeded.key]
        question = await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="comp.policy.by",
                scope={},
                text="Which date decides the policy?",
                detector="date_basis",
                why="Policy v1 and v2 pay differently.",
                blocking=True,
                options=[{"id": "close", "text": "The close date"}],
                department_id=await department_named(session, org_id, "Finance"),
                routed_to=[owner.id],
                routing_reason="comp.* is Finance's",
                status="asked",
            ),
        )
        assert question.id == f"Q-{cr_id.removeprefix('CR-')}-01"
        assert [q.id for q in await questions.open_for(session, owner.id)] == [
            question.id
        ]
        await questions.add_answer(
            session,
            org_id=org_id,
            qid=question.id,
            person_id=owner.id,
            option_id="close",
            other_text=None,
            card_version=0,
        )
        assert len(await questions.list_answers(session, [question.id])) == 1
        run = await crs.open_run(
            session,
            org_id=org_id,
            cr_id=cr_id,
            agent="LOGIQ",
            version="0.1.0",
            model="workhorse",
        )
        assert await crs.unfinished_runs(session) == [cr_id]
        await crs.finish_run(
            session, run.id, RunResult(outcome="error", error_kind="x")
        )
        assert await crs.unfinished_runs(session) == []
        latest = await crs.latest_run(session, cr_id)
        assert latest is not None
        assert latest.outcome == "error"
        for other in ("PROTOLAB", crs.TITLER):  # spend on the CR, never its stage run
            await crs.open_run(
                session,
                org_id=org_id,
                cr_id=cr_id,
                agent=other,
                version="0.1.0",
                model="workhorse",
            )
        latest_again = await crs.latest_run(session, cr_id)
        assert latest_again is not None
        assert latest_again.id == run.id
        assert await crs.unfinished_runs(session) == []  # those two never re-run it
        await crs.add_risk(
            session,
            org_id,
            cr_id,
            NewRisk(
                fingerprint="f" * 64,
                phase="provisional",
                impact=5,
                likelihood=3,
                level="High",
                drivers=[],
                floors=[],
                unmeasured=["money"],
                duration_estimate="1-3 weeks",
            ),
        )
        risk = await crs.latest_risk(session, cr_id)
        assert risk is not None
        assert (risk.impact, risk.level) == (5, "High")
