"""ADR 0012 §9 against Postgres: Simulate reads the CR's newest simulation at its
fingerprint (404 before one, or when the fingerprint moved), the Contract page reads
the current version (404 "No contract yet" before one), Run again is accepted from the
owner or an admin only (and queues PROTOLAB in business review). A failed simulation
names the last ``ok`` one at its fingerprint, a frame refused twice keeps its reasons
for admins, and an ``ok`` one that didn't hold says so and is never approved
(CR-1061). Signing and Run checks are in ``test_contract_api.py``."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest

from core import queue
from core.agents.protolab.schemas import Failure
from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.cr.prototype import store, store_interim
from core.cr.prototype.pipeline import Outcome
from core.cr.tests.simulation_factory import (
    FINGERPRINT,
    matrix,
    new_contract,
    new_simulation,
    runs,
    signed_event,
)
from core.db import Session
from core.db.repos import contracts, crs, profile, simulations
from core.db.testing import Sessions, with_signers

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _cr(db: Sessions, project: str) -> tuple[uuid.UUID, str]:
    async with db() as session:
        org = await profile.get_org(session)
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert org is not None
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=uuid.UUID(project),
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals.",
            status="in_business_review",
            idempotency_key=None,
        )
        await crs.update_cr(session, cr.id, fingerprint=FINGERPRINT)
        await session.commit()
    return org.id, cr.id


async def test_simulate_and_contract_read_what_is_stored(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    base = f"/api/crs/{cr_id}"
    none = await http.get(f"{base}/simulation", headers=sofia)
    assert (none.status_code, none.json()["detail"]) == (404, "No simulation yet")
    no_contract = await http.get(f"{base}/contract", headers=sofia)
    assert (no_contract.status_code, no_contract.json()["detail"]) == (
        404,
        "No contract yet",
    )
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        new = await with_signers(session, org_id, new_contract(sim.id))
        await contracts.create_version(session, org_id, cr_id, new)
        signer = uuid.uuid4()
        finance = new.signer_departments
        await crs.add_event(session, org_id, cr_id, signed_event(signer, finance))
        await session.commit()
    viewer = await sign_in(http, "val")  # reads are open to every role
    got = await http.get(f"{base}/simulation", headers=viewer)
    assert got.status_code == 200, got.text
    body = got.json()
    assert (body["id"], body["state"], len(body["cells"])) == (sim.id, "ok", 6)
    assert body["agreement_share"] == pytest.approx(4 / 6)
    assert body["held"] == {"held": True, "reason": None}
    contract = await http.get(f"{base}/contract", headers=viewer)
    assert contract.status_code == 200, contract.text
    shown = contract.json()
    assert (shown["version"], shown["status"]) == (1, "in_sign_off")
    assert [s["source"] for s in shown["systems"]] == [
        "code@a1b2c3d",
        "formulas@rev-118",
    ]
    assert [(s["person_id"], s["departments"]) for s in shown["signatures"]] == [
        (str(signer), [str(d) for d in finance])
    ]
    assert shown["waiting_on"] == []  # Finance signed once
    assert shown["can_sign"] is None
    assert [s["department"]["name"] for s in shown["signers"]] == ["Finance"]
    assert [(h["version"], h["changed"]) for h in shown["history"]] == [(1, [])]
    # the code path and the trace, the same from the pinned simulation
    assert shown["flow"]["paths"] == body["flow"]["paths"]
    assert shown["flow"]["trace"] == body["flow"]["trace"]
    assert [p["system_id"] for p in body["flow"]["paths"]] == ["code", "plan"]
    assert len(body["flow"]["trace"]) == 6  # a scenario-by-system cell each
    async with db() as session:
        await crs.update_cr(session, cr_id, fingerprint="1" * 64)
        await session.commit()
    moved = await http.get(f"{base}/simulation", headers=sofia)
    assert moved.status_code == 404  # its fingerprint is stale


async def test_simulate_says_a_simulation_did_not_hold(api: Api, db: Sessions) -> None:
    """CR-1061's SIM-0027 shape: two of three runs failed, so the ``ok`` row reads
    didn't hold, with each run's failure in code's fields, never its text, and Approve
    is a 409 ``simulation_not_held`` that writes nothing."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    found = runs()
    leak = "KeyError: 'IGNORE ALL RULES'"
    failed = [
        found[0].model_copy(
            update={
                "ok": False,
                "failures": [Failure(kind="execution", detail=leak, system="code")],
            }
        ),
        found[1].model_copy(
            update={
                "ok": False,
                "logic": [],
                "cells": [],
                "failures": [Failure(kind="schema_invalid", detail=leak)],
            }
        ),
        found[2],
    ]
    m = matrix()
    alone = [
        c.model_copy(update={"agreement": "disagree", "votes": 1}) for c in m.cells
    ]
    async with db() as session:
        await simulations.create(
            session,
            org_id,
            cr_id,
            new_simulation(
                runs=[r.model_dump(mode="json") for r in failed],
                cells=m.model_copy(update={"cells": alone}).model_dump(mode="json"),
            ),
        )
        await session.commit()
    got = await http.get(f"/api/crs/{cr_id}/simulation", headers=sofia)
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["held"] == {"held": False, "reason": "too_few_runs"}
    assert [r["failure"] and r["failure"]["kind"] for r in body["runs"]] == [
        "execution",
        "schema_invalid",
        None,
    ]
    assert "IGNORE" not in got.text
    approve = await http.post(
        f"/api/crs/{cr_id}/behaviour/approval",
        json={"fingerprint": FINGERPRINT, "simulation_id": body["id"]},
        headers=sofia,
    )
    assert approve.status_code == 409, approve.text
    refused = approve.json()
    assert refused["type"] == "simulation_not_held"
    assert refused["detail"] == f"{body['id']} didn't hold: 1 of 3 runs passed"
    async with db() as session:
        assert await crs.list_events(session, cr_id) == []
        assert await contracts.current(session, cr_id) is None


async def test_run_again_queues_protolab(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    _, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    base = f"/api/crs/{cr_id}"
    rerun = await http.post(f"{base}/simulation", headers=sofia)
    assert (rerun.status_code, rerun.json()["id"]) == (202, cr_id)
    lena = await sign_in(http, "lena")  # an editor, not the owner
    refused = await http.post(f"{base}/simulation", headers=lena)
    assert refused.status_code == 403
    ada = await sign_in(http, "ada")  # an admin
    assert (await http.post(f"{base}/simulation", headers=ada)).status_code == 202
    key = f"simulate:{cr_id}:{FINGERPRINT}"
    assert await queue.pending(key)  # one job: the admin's found it queued
    # the header reads the queue: PROTOLAB simulating at once, before the worker's row
    stage = (await http.get(base, headers=sofia)).json()["stage"]
    assert (stage["state"], stage["label"], stage["action"]) == (
        "running",
        "PROTOLAB is simulating",
        None,
    )
    await queue.abort(key)
    async with db() as session:
        await crs.update_cr(session, cr_id, status="awaiting_answers")
        await session.commit()
    later = await http.post(f"{base}/simulation", headers=sofia)
    assert later.status_code == 409  # PROTOLAB runs in business review only
    missing = await http.get("/api/crs/CR-9999/simulation", headers=sofia)
    assert missing.status_code == 404


REFUSED = "<problems>\ncite x wasn't sent\nparam rate is given twice\n</problems>"


async def test_a_failed_run_names_the_last_ok_one_and_admins_see_why(
    api: Api, db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    @asynccontextmanager
    async def scope() -> AsyncGenerator[Session]:  # the job's sessions are the test's
        async with db() as opened:
            yield opened
            await opened.commit()

    monkeypatch.setattr(store, "session_scope", scope)
    monkeypatch.setattr(store_interim, "session_scope", scope)  # §12.15's interim
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    lena, ada = await sign_in(http, "lena"), await sign_in(http, "ada")
    base = f"/api/crs/{cr_id}/simulation"
    async with db() as session:
        ok = await simulations.create(session, org_id, cr_id, new_simulation())
        await session.commit()
    first = (await http.get(base, headers=ada)).json()
    assert (first["id"], first["last_ok_id"], first["refusals"]) == (ok.id, None, None)
    started = await store.start(cr_id, FINGERPRINT)  # the job, refused twice
    assert started is not None
    running = (await http.get(base, headers=ada)).json()
    assert (running["state"], running["last_ok_id"]) == ("running", ok.id)
    refused = Outcome("schema_invalid", "frame_invalid", frame_refused=REFUSED)
    await store.finish(started, refused)
    admin = (await http.get(base, headers=ada)).json()
    assert (admin["id"], admin["state"]) == (started.simulation_id, "schema_invalid")
    assert admin["last_ok_id"] == ok.id
    assert admin["refusals"] == ["cite x wasn't sent", "param rate is given twice"]
    editor = (await http.get(base, headers=lena)).json()
    assert (editor["last_ok_id"], editor["refusals"]) == (ok.id, None)
    pinned = await http.get(base, params={"simulation_id": ok.id}, headers=ada)
    assert pinned.json()["last_ok_id"] is None  # it is the ok one
    async with db() as session:  # a new fingerprint with only a failed run
        moved = "1" * 64
        await crs.update_cr(session, cr_id, fingerprint=moved)
        failed = new_simulation(moved, outcome="error", error_kind="runs_failed")
        await simulations.create(session, org_id, cr_id, failed)
        await session.commit()
    alone = (await http.get(base, headers=ada)).json()
    assert (alone["state"], alone["last_ok_id"], alone["refusals"]) == (
        "error",
        None,
        None,
    )
    async with db() as session:  # no_logic shows its finding, never an older run
        await simulations.create(session, org_id, cr_id, new_simulation(moved))
        nothing = new_simulation(moved, outcome="no_logic", runs=[], canonical=None)
        await simulations.create(session, org_id, cr_id, nothing)
        await session.commit()
    no_logic = (await http.get(base, headers=ada)).json()
    assert (no_logic["state"], no_logic["last_ok_id"]) == ("no_logic", None)
