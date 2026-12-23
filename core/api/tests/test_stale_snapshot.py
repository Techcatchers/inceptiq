"""ADR 0015 task 2 against Postgres: a contract that closes after this CR simulated, on a
function both cite, makes the snapshot stale. Approve is a 409 with the problem type
``stale_snapshot`` and writes nothing; the CR page says so (the stage, For you,
``stale_baselines``); in sign-off the close holds even after every signature, and Run
again supersedes the version, goes back to business review and queues PROTOLAB."""

import json
import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core import queue
from core.api.tests.conftest import Api
from core.api.tests.test_approval_flow import with_signer
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import coverage, loop
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db.repos import contracts, crs, simulations
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

REF = "erp/commission.py#compute"
STALE = "stale_snapshot"


async def _reading(db: Sessions, org_id: uuid.UUID, cr_id: str) -> str:
    """An ``ok`` simulation of ``cr_id`` that read ``REF`` in its code system."""
    cells = new_simulation().cells
    assert isinstance(cells, dict)
    systems = cells["systems"]
    assert isinstance(systems, list)
    source: dict[str, JsonValue] = {
        "ref": REF, "path": "erp/commission.py", "start_line": 1, "text": "def compute"
    }  # fmt: skip
    read = [
        s | {"sources": [source]} if isinstance(s, dict) and s["id"] == "code" else s
        for s in systems
    ]
    async with db() as session:
        row = await simulations.create(
            session,
            org_id,
            cr_id,
            new_simulation(guessed=[], cells=cells | {"systems": read}),
        )
        await session.commit()
    return row.id


async def _neighbour_closes(db: Sessions, project: str) -> str:
    """Another CR of the project whose contract v1, changing ``REF``, closes now."""
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        new = new_contract(sim.id)
        cited = [
            s | {"touched": [{"ref": REF, "kind": "function"}]}
            if isinstance(s, dict) and s["id"] == "code"
            else s
            for s in new.systems
        ]
        await contracts.create_version(
            session, org_id, cr_id, new.model_copy(update={"systems": cited})
        )
        await contracts.mark_signed(session, cr_id, 1)
        await crs.update_cr(session, cr_id, status="approved_for_dev")
        await session.commit()
    return cr_id


async def _approve(
    http: AsyncClient, cr_id: str, who: dict[str, str], sim: str
) -> tuple[int, dict[str, JsonValue]]:
    got = await http.post(
        f"/api/crs/{cr_id}/behaviour/approval",
        json={"fingerprint": FINGERPRINT, "simulation_id": sim},
        headers=who,
    )
    return got.status_code, got.json()


async def test_approve_waits_for_run_again(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    sim = await _reading(db, org_id, cr_id)
    other = await _neighbour_closes(db, project)
    status, body = await _approve(http, cr_id, sofia, sim)
    assert (status, body["type"]) == (409, STALE)
    assert body["detail"] == (
        f"{other} was approved since you simulated; Run again to include its cases"
    )
    async with db() as session:
        assert [e.type for e in await crs.list_events(session, cr_id)] == []
        assert await contracts.current(session, cr_id) is None
    page = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert [b["cr"] for b in page["stale_baselines"]] == [other]
    assert page["stage"]["label"] == f"{other} was approved since you simulated"
    assert page["stage"]["action"]["kind"] == "rerun_simulation"
    cards = (await http.get(f"/api/crs/{cr_id}/for-you", headers=sofia)).json()
    assert cards["cards"][0]["kind"] == STALE


async def test_the_close_holds_and_run_again_goes_back_to_review(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    await with_signer(db, org_id, cr_id)
    sim = await _reading(db, org_id, cr_id)
    assert (await _approve(http, cr_id, sofia, sim))[0] == 200  # Finance signs next
    other = await _neighbour_closes(db, project)
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
    signed = await http.post(
        f"/api/crs/{cr_id}/contract/signatures",
        json={"version": 1, "fingerprint": FINGERPRINT, "departments": [str(finance)]},
        headers=lena,
    )
    assert signed.status_code == 200
    async with db() as session:
        held = await crs.get_cr(session, cr_id)
    assert held is not None
    assert held.status == "awaiting_approvals"  # every signature in, and still held
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=lena)).json()
    hold = shown["waiting_on"][0]
    assert hold["label"].startswith(f"{other} was approved")
    assert (hold["department"], hold["person"]) == (None, None)
    simulated = (await http.get(f"/api/crs/{cr_id}/simulation", headers=sofia)).json()
    assert simulated["can_rerun"]
    assert (
        await http.post(f"/api/crs/{cr_id}/simulation", headers=lena)
    ).status_code == 403
    rerun = await http.post(f"/api/crs/{cr_id}/simulation", headers=sofia)
    assert rerun.status_code == 202
    again = await http.post(f"/api/crs/{cr_id}/simulation", headers=sofia)
    assert again.status_code == 202  # a second press: the queued run answers
    async with db() as session:
        back = await crs.get_cr(session, cr_id)
        versions = await contracts.list_versions(session, cr_id)
        events = await crs.list_events(session, cr_id)
    assert back is not None
    assert back.status == "in_business_review"
    assert [v.status for v in versions] == ["superseded"]
    superseded = [e.reason for e in events if e.type == "contract_superseded"]
    assert len(superseded) == 1  # the second press superseded nothing more
    assert superseded == [
        f"{other} was approved since this simulated, so contract v1 was superseded"
    ]
    key = f"simulate:{cr_id}:{FINGERPRINT}"
    assert await queue.pending(key)
    await queue.abort(key)


async def _follow_up_closes(
    db: Sessions, project: str, parent: str, systems: tuple[str, ...]
) -> str:
    """A CR whose contract v1, approved alone, inherits ``systems`` of ``parent``'s v1,
    closed through ``loop.close_signing``."""
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        inherits = [
            coverage.Baseline(
                cr=parent,
                version=1,
                system=s,
                label=s,
                refs=[],
                closed_at=sim.started_at,
            ).model_dump(mode="json")
            for s in systems
        ]
        new = new_contract(sim.id).model_copy(
            update={
                "inherits": inherits,
                "approved_alone": True,
                "approved_alone_level": "Very Low",
            }
        )
        await contracts.create_version(session, org_id, cr_id, new)
        cr = await crs.update_cr(session, cr_id, status="awaiting_approvals")
        assert cr is not None
        await loop.close_signing(session, cr)
        await session.commit()
    return cr_id


async def _parent(db: Sessions, cr_id: str) -> tuple[str, list[tuple[str, str | None]]]:
    async with db() as session:
        row = await crs.get_cr(session, cr_id)
        events = await crs.list_events(session, cr_id)
    assert row is not None
    marks = [(e.type, e.reason) for e in events if e.type == "contract_replaced"]
    return row.status, marks


async def test_a_close_replaces_its_parent_per_system(api: Api, db: Sessions) -> None:
    """ADR 0015 §6: partly replaced keeps the parent's status; wholly, ``superseded``."""
    http, project = await start(api, db)
    part = await _neighbour_closes(db, project)
    one = await _follow_up_closes(db, project, part, ("code",))
    status, marks = await _parent(db, part)
    assert status == "approved_for_dev"
    sofia = await sign_in(http, "sofia")
    for tab in ("timeline", "conversation"):  # the event renders: never a 500
        shown = await http.get(f"/api/crs/{part}/{tab}", headers=sofia)
        assert shown.status_code == 200, (tab, shown.text)
    timeline = (await http.get(f"/api/crs/{part}/timeline", headers=sofia)).json()
    assert "contract_replaced" in json.dumps(timeline)
    page = await http.get(f"/api/crs/{part}", headers=await sign_in(http, "sofia"))
    replaced = page.json()["replaced"]
    assert (replaced["whole"], [s["cr"] for s in replaced["systems"]]) == (False, [one])
    assert replaced["at"] == replaced["systems"][0]["at"]
    assert [k["system"] for k in replaced["kept"]] == ["plan"]  # still checked on v1
    assert marks == [
        (
            "contract_replaced",
            f"{one}'s contract v1 replaces code; nothing it signed changes",
        )
    ]
    whole = await _neighbour_closes(db, project)
    both = await _follow_up_closes(db, project, whole, ("code", "plan"))
    status, marks = await _parent(db, whole)
    assert status == "superseded"
    assert len(marks) == 1
    async with db() as session:
        events = await crs.list_events(session, whole)
    moved = [e for e in events if e.type == "status_changed"][-1]
    assert (moved.to_status, moved.data) == ("superseded", {"superseded_by": both})


async def test_run_again_in_sign_off_needs_a_stale_snapshot(
    api: Api, db: Sessions
) -> None:
    """A neighbour that never closed leaves the version in sign-off alone: 409."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    await with_signer(db, org_id, cr_id)
    sim = await _reading(db, org_id, cr_id)
    assert (await _approve(http, cr_id, sofia, sim))[0] == 200
    refused = await http.post(f"/api/crs/{cr_id}/simulation", headers=sofia)
    assert refused.status_code == 409
    async with db() as session:
        versions = await contracts.list_versions(session, cr_id)
        row = await crs.get_cr(session, cr_id)
    assert [v.status for v in versions] == ["in_sign_off"]
    assert row is not None
    assert row.status == "awaiting_approvals"


async def test_run_again_in_sign_off_while_archived_is_refused(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    await with_signer(db, org_id, cr_id)
    sim = await _reading(db, org_id, cr_id)
    assert (await _approve(http, cr_id, sofia, sim))[0] == 200
    await _neighbour_closes(db, project)
    async with db() as session:
        row = await crs.get_cr(session, cr_id)
        assert row is not None
        await crs.update_cr(
            session, cr_id, archived_at=datetime.now(UTC), archived_by=row.owner_id
        )
        await session.commit()
    refused = await http.post(f"/api/crs/{cr_id}/simulation", headers=sofia)
    assert refused.status_code == 409
    async with db() as session:
        versions = await contracts.list_versions(session, cr_id)
    assert [v.status for v in versions] == ["in_sign_off"]  # nothing superseded
