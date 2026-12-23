"""ADR 0012 §6, §9 against Postgres and the test Redis: Run checks answers 200 from
stored data while the index holds the commit the contract read, and 202 once it holds
a newer one: the contract as it stands, ``conformance.rederiving`` naming the system
and the commit its job reads, and the job queued under ``rederive:<cr>:<system>``.
``get_contract`` keeps naming it while the job is queued, even while its own sync has
the resource queued, so the page polls; and 200 again once the index is back at the
commit the contract read."""

import json
import uuid

import pytest
from httpx import AsyncClient

from core import queue
from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import rederive
from core.cr.tests.rederive_world import REPO, connect, synced_at
from core.cr.tests.simulation_factory import new_contract, new_simulation
from core.db.cr_rows import NewContract, NewSimulation
from core.db.repos import connections, contracts, crs, simulations
from core.db.rows import ConnectionRow
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
SYSTEM = "code:acme/comp"
READ = "a1b2c3d"
"""The commit the factory's simulation read for its code system."""
FIX = "f" * 40


def _named(row: NewSimulation | NewContract) -> str:
    """The factory's row as JSON, its code system named as PROTOLAB names a repo."""
    raw = json.dumps(row.model_dump(mode="json"))
    raw = raw.replace('"system": "code"', f'"system": "{SYSTEM}"')
    return raw.replace('"id": "code"', f'"id": "{SYSTEM}"')


def _simulation() -> NewSimulation:
    return NewSimulation.model_validate_json(_named(new_simulation(guessed=[])))


def _contract(simulation_id: str) -> NewContract:
    return NewContract.model_validate_json(_named(new_contract(simulation_id)))


async def _signed(api: Api, db: Sessions) -> tuple[AsyncClient, str, ConnectionRow]:
    """A signed contract approved for development, its repo synced at ``READ``."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    await queue.abort(rederive.key(cr_id, SYSTEM))  # CR ids repeat across test runs
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, _simulation())
        await contracts.create_version(session, org_id, cr_id, _contract(sim.id))
        await contracts.mark_signed(session, cr_id, 1)
        await crs.update_cr(session, cr_id, status="approved_for_dev")
        row = await connect(session, uuid.UUID(project), READ)
        await session.commit()
    return http, cr_id, row


async def test_run_checks_queues_act_6_at_a_newer_commit(
    api: Api, db: Sessions
) -> None:
    http, cr_id, row = await _signed(api, db)
    sofia = await sign_in(http, "sofia")
    url = f"/api/crs/{cr_id}/contract/conformance"
    same = await http.post(url, headers=sofia)
    assert same.status_code == 200, same.text
    assert same.json()["conformance"]["rederiving"] == []
    async with db() as session:
        await synced_at(session, row, FIX)  # the fix branch, synced
        await session.commit()
    queued = await http.post(url, headers=sofia)
    assert queued.status_code == 202, queued.text
    body = queued.json()
    reading = {"system": SYSTEM, "commit": FIX}
    assert body["conformance"]["rederiving"] == [reading]
    assert body["conformance"]["cells"] == same.json()["conformance"]["cells"]
    key = rederive.key(cr_id, SYSTEM)
    assert await queue.pending(key)
    async with db() as session:  # the job's own sync marks the resource queued
        await connections.set_sync(
            session, row.project_id, row.id, REPO, {"status": "queued"}
        )
        await session.commit()
    again = await http.post(url, headers=sofia)  # a second click: the same job
    assert again.status_code == 202
    assert again.json()["conformance"]["rederiving"] == [reading]
    polled = await http.get(f"/api/crs/{cr_id}/contract", headers=sofia)
    assert polled.json()["conformance"]["rederiving"] == [reading]
    await queue.abort(key)  # no worker here
    done = await http.get(f"/api/crs/{cr_id}/contract", headers=sofia)
    assert done.json()["conformance"]["rederiving"] == []
    async with db() as session:  # the index back at the commit the contract read
        await synced_at(session, row, READ)
        await session.commit()
    back = await http.post(url, headers=sofia)
    assert back.status_code == 200, back.text


async def test_a_queue_that_wont_take_the_job_answers_503(
    api: Api, db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    http, cr_id, row = await _signed(api, db)
    sofia = await sign_in(http, "sofia")

    async def down(*_: object, **__: object) -> bool:
        raise ConnectionError("redis")

    monkeypatch.setattr(rederive, "enqueue", down)
    async with db() as session:
        await synced_at(session, row, FIX)
        await session.commit()
    refused = await http.post(f"/api/crs/{cr_id}/contract/conformance", headers=sofia)
    assert refused.status_code == 503, refused.text
    assert refused.json()["detail"] == "The worker queue isn't answering: try again"
