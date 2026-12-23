"""QA for ADR 0012 §12.15 through the API on Postgres: a first simulation in business
review whose two runs' calls and provisional view are stored (``simulations.evaluating``)
while the evaluator scores. Simulate reads ``phase: evaluating`` with ``state`` still
running; Approve is 409 with its words; the stage has no button and For you no approve
or sign card (test 4); Try your own and Keep are 409 (test 5); the Timeline lists the
runs' calls and an admin alone opens one with its frame and run (test 9)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, sign_in, start
from core.cr import prototype
from core.cr.tests.simulation_factory import matrix, runs, simulation_row
from core.db.cr_rows import NewSimulation, RunResult
from core.db.repos import crs, explorations, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
EVALUATING = "PROTOLAB is still evaluating which run to pick"
CALLS = [  # the frame, both runs, Run 2's cases: what the interim records
    ("workhorse", "frame", None),
    ("workhorse", "logic", 1),
    ("crosscheck", "logic", 2),
    ("crosscheck", "cases", 2),
]


async def _evaluating(db: Sessions, cr_id: str) -> tuple[str, str, list[uuid.UUID]]:
    """The CR in business review, its simulation open with the interim written."""
    at = datetime.now(UTC) - timedelta(minutes=4)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        read = await crs.latest_run(session, cr.id)  # LOGIQ's read is done
        if read is not None and read.outcome is None:  # only PROTOLAB is open
            await crs.finish_run(session, read.id, RunResult(outcome="ok"))
        cr = await crs.update_cr(session, cr.id, status="in_business_review")
        fp = await prototype.fingerprint_of(session, cr)
        cr = await crs.update_cr(session, cr.id, fingerprint=fp)
        ids: list[uuid.UUID] = []
        for n, (model, purpose, run) in enumerate(CALLS):
            ran = await explorations.record_run(
                session,
                org_id=cr.org_id,
                cr_id=cr.id,
                agent="PROTOLAB",
                version="0.7.0",
                model=model,
                started_at=at + timedelta(seconds=n),
                result=RunResult(
                    outcome="ok",
                    purpose=purpose,
                    run=run,
                    cost_microusd=1000,
                    ended_at=at + timedelta(seconds=n + 20),
                ),
            )
            ids.append(ran.id)
        sim = await simulations.create(
            session, cr.org_id, cr.id, NewSimulation(fingerprint=fp)
        )
        done = simulation_row(cr.id, fp)
        two = runs()[:2]
        linked = [
            r.model_copy(update={"agent_run_id": ids[i + 1]}) for i, r in enumerate(two)
        ]
        interim: dict[str, Any] = {
            "at": datetime.now(UTC).isoformat(),
            "frame": done.frame,
            "records": done.records,
            "record_source": done.record_source,
            "runs": [r.model_dump(mode="json") for r in linked],
            "cells": matrix().model_dump(mode="json"),
            "picks": [],
            "cases": None,
            "baselines": [],
        }
        assert await simulations.evaluating(
            session, sim.id, interim=interim, agent_run_ids=ids
        )
        await session.commit()
    return sim.id, fp, ids


async def test_while_it_evaluates_nothing_approves_tries_or_keeps(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = (
        await http.post(
            f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
        )
    ).json()["id"]
    sim_id, fp, _ = await _evaluating(db, cr_id)

    got = (await http.get(f"/api/crs/{cr_id}/simulation", headers=sofia)).json()
    assert (got["id"], got["state"], got["phase"]) == (sim_id, "running", "evaluating")
    assert (got["held"], got["evaluation"], got["asked"]) == (None, None, [])
    assert got["cells"]  # the runs' figures, provisional

    approve = await http.post(
        f"/api/crs/{cr_id}/behaviour/approval",
        json={"fingerprint": fp, "simulation_id": sim_id},
        headers=sofia,
    )
    assert (approve.status_code, approve.json()["detail"]) == (409, EVALUATING)

    stage = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()["stage"]
    assert (stage["step"], stage["label"], stage["action"]) == (
        "simulate",
        "PROTOLAB is evaluating which run to pick",
        None,
    )
    cards = (await http.get(f"/api/crs/{cr_id}/for-you", headers=sofia)).json()
    kinds = {c["kind"] for c in cards["cards"]}
    assert not kinds & {"approve_behaviour", "sign", "contract", "question"}, kinds

    record = {"deal_id": "DL-9001", "amount_cents": 100}
    tried = await http.post(
        f"/api/crs/{cr_id}/simulation/try", json={"record": record}, headers=sofia
    )
    assert (tried.status_code, tried.json()["detail"]) == (
        409,
        "PROTOLAB hasn't simulated it yet",
    )
    kept = await http.post(
        f"/api/crs/{cr_id}/simulation/records",
        json={
            "record": record,
            "kind": "boundary",
            "title": "A small deal",
            "simulation_id": sim_id,
        },
        headers=sofia,
    )
    assert kept.status_code == 409, kept.text


async def test_the_timeline_lists_the_runs_calls_and_admins_open_one(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    ada, sofia, val = [await sign_in(http, u) for u in ("ada", "sofia", "val")]
    cr_id = (
        await http.post(
            f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
        )
    ).json()["id"]
    sim_id, _, ids = await _evaluating(db, cr_id)

    steps = (await http.get(f"/api/crs/{cr_id}/timeline/steps", headers=ada)).json()
    step = next(s for s in steps["steps"] if s.get("simulation_id") == sim_id)
    assert (step["agent"], step["outcome"]) == ("PROTOLAB", None)
    models: list[dict[str, Any]] = step["models"] or []
    listed = {str(c["id"]) for m in models for c in m["calls_detail"]}
    assert listed == {str(i) for i in ids}  # the frame, both runs, the cases

    logic = ids[1]
    url = f"/api/crs/{cr_id}/timeline/calls/{logic}"
    opened = await http.get(url, headers=ada)
    assert opened.status_code == 200, opened.text
    body = opened.json()
    assert (body["simulation_id"], body["call"]["purpose"]) == (sim_id, "logic")
    assert body["missing"] is None  # the run's own output, through as_shown
    assert body["output"] is not None
    for caller in (sofia, val):
        assert (await http.get(url, headers=caller)).status_code == 403
    for caller in (sofia, val):  # everyone sees the step; only an admin its calls
        mine = (
            await http.get(f"/api/crs/{cr_id}/timeline/steps", headers=caller)
        ).json()
        theirs = next(s for s in mine["steps"] if s.get("simulation_id") == sim_id)
        assert (theirs["outcome"], theirs["models"]) == (None, None)
