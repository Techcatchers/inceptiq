"""Follow-up notices' routes (ADR 0015 §13) against Postgres: ``get_notices`` per project,
leaving out dismissed notices, archived parents and withdrawn follow-ups; ``seen``
idempotent and ignoring another person's IDs; dismiss and restore (Undo) with a 404 for
another person's notice; a viewer through the gate on all three POSTs; and the notice
first in the parent's For you.

The story: Sofia's CR-A is approved; Val (a viewer) signed it for Sales Ops and Tomas
for Finance. Lena requests a change; her follow-up's contract replaces CR-A's code
system, and Finance signs it."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, grant_roles, sign_in, start
from core.api.tests.test_follow_ups import _approved  # pyright: ignore[reportPrivateUsage]
from core.cr import lineage_close, notices
from core.cr.bundle import as_person
from core.cr.coverage import Baseline, InheritedCase
from core.cr.tests.simulation_factory import new_contract, new_simulation, signed_event
from core.db.repos import contracts, crs, profile, simulations
from core.db.repos import notices as states
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _world(api: Api, db: Sessions) -> tuple[AsyncClient, str, str, str]:
    """The project, CR-A (closed, signed by Val and Tomas) and Lena's open follow-up."""
    http, project = await start(api, db)
    ada = await sign_in(http, "ada")
    await grant_roles(http, ada, project, {"val": ["Sales Ops"]})
    parent = await _approved(db, project)
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        sales = await department_named(session, org.id, "Sales Ops")
        finance = await department_named(session, org.id, "Finance")
        assert sales is not None
        assert finance is not None
        await contracts.freeze_signers(
            session,
            parent,
            1,
            departments=[sales, finance],
            people=[],
            approved_alone_level=None,
            unmatched_floors=[],
        )
        for login, department in (("val", sales), ("tomas", finance)):
            who = await profile.ensure_person(
                session, login=login, app_role="editor", seen=True
            )
            assert who is not None
            await crs.add_event(
                session, org.id, parent, signed_event(who.id, [department])
            )
        await session.commit()
    made = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": TEXT, "follows": parent},
        headers=await sign_in(http, "lena"),
    )
    assert made.status_code == 202, made.text
    return http, project, parent, str(made.json()["id"])


async def _close(db: Sessions, child: str, parent: str) -> None:
    """The follow-up's contract closes, inheriting CR-A's code system with every
    scenario the same, and Finance in its signer set."""
    async with db() as session:
        cr = await crs.get_cr(session, child)
        assert cr is not None
        finance = await department_named(session, cr.org_id, "Finance")
        assert finance is not None
        sim = await simulations.create(session, cr.org_id, child, new_simulation())
        same = [
            InheritedCase(id=f"I-0{n}", signed_id=f"S{n}", expected={}, result="same")
            for n in (1, 2)
        ]
        entry = Baseline(
            cr=parent,
            version=1,
            system="code",
            label="ERPNext",
            refs=[],
            closed_at=datetime.now(UTC),
            scenarios=same,
        )
        new = new_contract(sim.id).model_copy(
            update={"inherits": [entry.model_dump(mode="json")]}
        )
        await contracts.create_version(session, cr.org_id, child, new)
        await contracts.freeze_signers(
            session,
            child,
            1,
            departments=[finance],
            people=[],
            approved_alone_level=None,
            unmatched_floors=[],
        )
        row = await contracts.mark_signed(session, child, 1)
        assert row is not None
        await crs.update_cr(session, child, status="approved_for_dev")
        await lineage_close.after_signed(session, cr, row)
        await session.commit()


async def _notices(
    http: AsyncClient, project: str, who: dict[str, str]
) -> list[dict[str, Any]]:
    got = await http.get("/api/notices", params={"project_id": project}, headers=who)
    assert got.status_code == 200, got.text
    return got.json()


def _kinds(items: list[dict[str, Any]]) -> list[str]:
    return [i["notice"]["kind"] for i in items]


async def test_started_notice_goes_to_the_owner_and_leaves_when_withdrawn(
    api: Api, db: Sessions
) -> None:
    http, project, parent, child = await _world(api, db)
    sofia, val = await sign_in(http, "sofia"), await sign_in(http, "val")
    [item] = await _notices(http, project, sofia)
    assert {k: item[k] for k in ("cr_id", "cr_title", "project_id")} == {
        "cr_id": parent,
        "cr_title": "Pay 8%",
        "project_id": project,
    }
    notice = item["notice"]
    assert (notice["kind"], notice["version"], notice["seen"]) == (
        "follow_up_started",
        1,
        False,
    )
    assert notice["follow_up"]["cr"] == child
    assert notice["follow_up"]["requester"]["display_name"] == "lena"
    assert await _notices(http, project, val) == []  # not closed: no signer notice
    mine = (await http.get(f"/api/crs/{parent}/for-you", headers=sofia)).json()
    first = mine["cards"][0]
    assert (first["kind"], first["id"]) == ("follow_up_started", notice["id"])
    assert "seen" not in first
    async with db() as session:
        await crs.update_cr(session, child, status="withdrawn")
        await session.commit()
    assert await _notices(http, project, sofia) == []


async def test_the_close_notifies_the_requester_and_signers_only_notified(
    api: Api, db: Sessions
) -> None:
    http, project, parent, child = await _world(api, db)
    await _close(db, child, parent)
    sofia, val = await sign_in(http, "sofia"), await sign_in(http, "val")
    [owner] = await _notices(http, project, sofia)  # started gave way to replaced
    notice = owner["notice"]
    assert (notice["kind"], notice["yours"], notice["whole"]) == (
        "contract_replaced",
        "requester",
        False,
    )
    assert (notice["same"], notice["changed"], notice["added"]) == (2, [], 2)
    assert [s["system"] for s in notice["systems"]] == ["code"]
    assert [s["system"] for s in notice["kept"]] == ["plan"]
    assert notice["by"]["cr"] == child
    [signer] = await _notices(http, project, val)  # a viewer who signed
    assert signer["notice"]["yours"] == "signer"
    assert signer["notice"]["signed_for"]["name"] == "Sales Ops"
    for login in ("tomas", "lena", "ada"):  # brought in, its requester, an admin
        assert await _notices(http, project, await sign_in(http, login)) == [], login
    async with db() as session:  # the bell reads only parents someone could be told on
        org = await profile.get_org(session)
        assert org is not None
        people = {p.login: p.id for p in await profile.list_people(session, org.id)}
        scope = uuid.UUID(project)

        async def parents(login: str) -> list[str]:
            who = people[login]
            return await crs.with_events(
                session, scope, notices.TYPES, person_id=who, actor=as_person(who)
            )

        assert await parents("val") == [parent]  # she signed it
        assert await parents("sofia") == [parent]  # it's hers
        assert await parents("ada") == []  # an admin, unrelated: never even loaded
    mine = (await http.get(f"/api/crs/{parent}/for-you", headers=val)).json()
    assert mine["cards"][0]["kind"] == "contract_replaced"
    cr = (await http.get(f"/api/crs/{parent}", headers=val)).json()
    assert cr["counts"]["needs_you"] == 0  # notices never count


async def test_seen_dismiss_and_restore(api: Api, db: Sessions) -> None:
    http, project, parent, child = await _world(api, db)
    await _close(db, child, parent)
    val, ada = await sign_in(http, "val"), await sign_in(http, "ada")
    [item] = await _notices(http, project, val)
    nid = item["notice"]["id"]
    seen = {"ids": [nid, 999_999_999]}
    for _ in range(2):  # a viewer, idempotent, an unknown ID ignored
        got = await http.post("/api/notices/seen", json=seen, headers=val)
        assert got.status_code == 204, got.text
    assert (await _notices(http, project, val))[0]["notice"]["seen"] is True
    got = await http.post("/api/notices/seen", json={"ids": [nid]}, headers=ada)
    assert got.status_code == 204  # not Ada's: ignored, never a 404
    async with db() as session:
        admin = await profile.ensure_person(
            session, login="ada", app_role="admin", seen=True
        )
        assert admin is not None
        assert await states.states(session, admin.id, [nid]) == {}
    for path in ("dismiss", "restore"):  # another person's notice
        got = await http.post(f"/api/notices/{nid}/{path}", headers=ada)
        assert got.status_code == 404, path
        assert got.json()["detail"] == "No such notice"
    assert (
        await http.post("/api/notices/999999999/dismiss", headers=val)
    ).status_code == 404
    for _ in range(2):
        assert (
            await http.post(f"/api/notices/{nid}/dismiss", headers=val)
        ).status_code == 204
    assert await _notices(http, project, val) == []
    cards = (await http.get(f"/api/crs/{parent}/for-you", headers=val)).json()["cards"]
    assert "contract_replaced" not in [c["kind"] for c in cards]
    for _ in range(2):
        assert (
            await http.post(f"/api/notices/{nid}/restore", headers=val)
        ).status_code == 204
    assert _kinds(await _notices(http, project, val)) == ["contract_replaced"]


async def test_project_filter_and_archived_parents(api: Api, db: Sessions) -> None:
    http, project, parent, _ = await _world(api, db)
    sofia, ada = await sign_in(http, "sofia"), await sign_in(http, "ada")
    other = await http.post("/api/projects", json={"name": "Other"}, headers=ada)
    assert await _notices(http, other.json()["id"], sofia) == []
    missing = await http.get(
        "/api/notices", params={"project_id": str(uuid.uuid4())}, headers=sofia
    )
    assert missing.status_code == 404
    assert _kinds(await _notices(http, project, sofia)) == ["follow_up_started"]
    async with db() as session:
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        await crs.update_cr(
            session, parent, archived_at=datetime.now(UTC), archived_by=owner.id
        )
        await session.commit()
    assert await _notices(http, project, sofia) == []
