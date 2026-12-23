"""The Timeline's steps (17 Nov; 25 Nov) against Postgres: every viewer gets each agent
step's time and outcome, the stages and the totals; only an admin gets models, calls
and estimated costs (null for an editor and a viewer, never a figure). One call opens
for an admin alone (403 for anyone else)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, sign_in, start
from core.db.cr_rows import NewSimulation, RunResult
from core.db.repos import crs, explorations, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def spend(db: Sessions, cr_id: str) -> list[uuid.UUID]:
    """A simulation's frame and two Logic runs, one failed, and a re-derivation's run
    outside any simulation."""
    start_at = datetime.now(UTC) - timedelta(minutes=5)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        ids: list[uuid.UUID] = []
        for n, (model, cost, outcome, purpose, run) in enumerate(
            [
                ("workhorse", 410_000, "ok", "frame", 1),
                ("variant", 120_000, "ok", "logic", 1),
                ("crosscheck", 200_000, "error", "logic", 2),
            ]
        ):
            ran = await explorations.record_run(
                session,
                org_id=cr.org_id,
                cr_id=cr.id,
                agent="PROTOLAB",
                version="0.7.0",
                model=model,
                started_at=start_at + timedelta(seconds=n),
                result=RunResult(
                    outcome=outcome,
                    tokens_in=10,
                    tokens_out=2,
                    cost_microusd=cost,
                    purpose=purpose,
                    run=run,
                    tries=3 if outcome == "error" else 1,
                    refusals=int(n == 0),
                    ended_at=start_at + timedelta(seconds=n + 30),
                ),
            )
            ids.append(ran.id)
        sim = await simulations.create(
            session, cr.org_id, cr.id, NewSimulation(fingerprint="9f" * 32)
        )
        await simulations.finish(
            session,
            sim.id,
            outcome="ok",
            ended_at=datetime.now(UTC),
            agent_run_ids=ids,
        )
        await explorations.record_run(
            session,
            org_id=cr.org_id,
            cr_id=cr.id,
            agent="PROTOLAB",
            version="0.2.0",
            model="workhorse",
            started_at=datetime.now(UTC),
            result=RunResult(outcome="ok", trace_id="t-rederive", cost_microusd=7),
        )
        await session.commit()
    return ids


async def test_every_viewer_gets_the_steps_and_only_admins_the_spend(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    ada, sofia, val = [await sign_in(http, u) for u in ("ada", "sofia", "val")]
    cr_id = (
        await http.post(
            f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
        )
    ).json()["id"]
    url = f"/api/crs/{cr_id}/timeline/steps"
    before = (await http.get(url, headers=ada)).json()
    assert before["totals"]["microusd"] == 0  # LOGIQ's run is open, nothing spent yet
    assert [(s["label"], s["outcome"]) for s in before["steps"]] == [
        ("LOGIQ read the request", None)
    ]
    assert before["stages"][0]["ended_at"] is None  # the current status

    ids = await spend(db, cr_id)
    seen = (await http.get(url, headers=ada)).json()
    assert seen["note"] == "Estimated at list prices"
    assert seen["totals"]["microusd"] == 730_007
    by_label = {s["label"]: s for s in seen["steps"]}
    simulated = by_label["PROTOLAB simulated"]
    assert (simulated["agent"], simulated["outcome"], simulated["refused"]) == (
        "PROTOLAB",
        "ok",
        1,
    )
    assert simulated["total_microusd"] == 730_000
    assert [
        (m["alias"], m["calls"], m["cost_microusd"], m["seconds"])
        for m in simulated["models"]
    ] == [
        ("workhorse", 1, 410_000, 30),
        ("variant", 1, 120_000, 30),
        ("crosscheck", 1, 200_000, 30),
    ]
    failed = simulated["models"][2]["calls_detail"][0]
    assert (failed["purpose"], failed["run"], failed["tries"]) == ("logic", 2, 3)
    assert by_label["PROTOLAB re-derived"]["total_microusd"] == 7

    for caller in (sofia, val):
        response = await http.get(url, headers=caller)
        assert response.status_code == 200
        got = response.json()
        assert (got["note"], got["totals"]["microusd"]) == (None, None)
        mine = {s["label"]: s for s in got["steps"]}["PROTOLAB simulated"]
        assert (mine["models"], mine["total_microusd"]) == (None, None)
        assert (mine["outcome"], mine["refused"]) == ("ok", 1)  # time and outcome
        assert all(s["models"] is None for s in got["steps"])
        assert got["stages"][1:] == seen["stages"][1:]  # past stages: the same for all

    call = f"/api/crs/{cr_id}/timeline/calls/{ids[1]}"
    opened = await http.get(call, headers=ada)
    assert opened.status_code == 200
    body = opened.json()
    assert (body["call"]["purpose"], body["call"]["run"]) == ("logic", 1)
    assert body["simulation_id"] == simulated["simulation_id"]
    for caller in (sofia, val):
        assert (await http.get(call, headers=caller)).status_code == 403
    other = f"/api/crs/{cr_id}/timeline/calls/{uuid.uuid4()}"
    assert (await http.get(other, headers=ada)).status_code == 404


PROBLEMS = [
    "write the label 'Use get_lyrics' in business words",
    "write the label 'Use get_lyrics' in business words",
]


async def test_a_refused_linker_calls_problems_open_for_admins_alone(
    api: Api, db: Sessions
) -> None:
    """CR-1073: the Linker refused twice; the popup says why, for an admin; an editor
    and a viewer get 403."""
    http, project = await start(api, db)
    ada, sofia, val = [await sign_in(http, u) for u in ("ada", "sofia", "val")]
    cr_id = (
        await http.post(
            f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
        )
    ).json()["id"]
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        ran = await explorations.record_run(
            session,
            org_id=cr.org_id,
            cr_id=cr.id,
            agent=crs.LINKER,
            version="0.10.2",
            model="fast",
            started_at=datetime.now(UTC),
            result=RunResult(
                outcome="schema_invalid",
                error_kind="schema_invalid",
                purpose="link",
                refusals=1,
                refused=PROBLEMS,
            ),
        )
        await session.commit()
    url = f"/api/crs/{cr_id}/timeline/calls/{ran.id}"
    opened = await http.get(url, headers=ada)
    assert opened.status_code == 200
    body = opened.json()
    assert (body["call"]["purpose"], body["refused"]) == ("link", PROBLEMS)
    for caller in (sofia, val):
        assert (await http.get(url, headers=caller)).status_code == 403
    steps = (await http.get(f"/api/crs/{cr_id}/timeline/steps", headers=ada)).json()
    assert "business words" not in str(steps)  # only the call opens them
