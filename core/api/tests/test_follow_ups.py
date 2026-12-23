"""Change this (ADR 0015 §2, §8) against Postgres: ``create_cr`` with ``follows`` makes
a follow-up pinned to the parent's closed contract version, with a ``followed_up``
event on the parent and ``data.follows`` on its ``received`` event; the 422 for
another project's CR and the 409s (archived, not approved, an open follow-up, an
archived one, no connection); an approved-alone parent qualifies; ``CrOut``'s lineage
fields; and two presses at once, under the parent's lock, make one follow-up."""

import asyncio
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient

from core.api.cr_create import NOT_CONNECTED
from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import intake, lineage
from core.cr.bundle import ARCHIVED
from core.cr.tests.simulation_factory import new_contract, new_simulation
from core.db.repos import contracts, crs, profile, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _approved(
    db: Sessions, project: str, *, alone: bool = False, signed: bool = True
) -> str:
    """A CR of ``project`` with contract v1, closed and approved for dev when
    ``signed`` (by its requester alone when ``alone``)."""
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        new = new_contract(sim.id)
        if alone:
            new = new.model_copy(
                update={"approved_alone": True, "approved_alone_level": "Very Low"}
            )
        await contracts.create_version(session, org_id, cr_id, new)
        if signed:
            await contracts.mark_signed(session, cr_id, 1)
            await crs.update_cr(session, cr_id, status="approved_for_dev")
        await session.commit()
    return cr_id


async def _change(
    http: AsyncClient, project: str, parent: str, who: dict[str, str]
) -> tuple[int, dict[str, object]]:
    made = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": TEXT, "follows": parent},
        headers=who,
    )
    return made.status_code, made.json()


async def test_change_this_links_a_follow_up(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, val = await sign_in(http, "sofia"), await sign_in(http, "val")
    parent = await _approved(db, project)
    before = (await http.get(f"/api/crs/{parent}", headers=sofia)).json()
    assert (before["can_change"], before["followed_by"]) == (True, [])
    assert (before["follows"], before["replaced"], before["overlaps"]) == (
        None,
        None,
        0,
    )
    assert before["stale_baselines"] == []
    prefill = before["change_prefill"]
    assert {k: v for k, v in prefill.items() if k != "closed_at"} == {
        "text": "Pay 8% commission on closed deals.",
        "auto_route_departments": [],
        "auto_route_people": [],
        "version": 1,
    }
    assert prefill["closed_at"]  # the composer's "approved 2 days ago"
    viewer = (await http.get(f"/api/crs/{parent}", headers=val)).json()
    assert viewer["can_change"] is False  # creating a request is the editor gate
    status, body = await _change(http, project, parent, sofia)
    assert status == 202, body
    child = str(body["id"])
    async with db() as session:
        row = await crs.get_cr(session, child)
        assert row is not None
        assert (row.follows_id, row.follows_version) == (parent, 1)
        received = (await crs.list_events(session, child))[0]
        assert received.data == {"follows": {"cr": parent, "version": 1}}
        marks = [
            e for e in await crs.list_events(session, parent) if e.type == "followed_up"
        ]
        assert [(e.data, e.reason) for e in marks] == [
            ({"cr": child}, f"Being changed in {child}")
        ]
        signed = await contracts.current(session, parent)
    assert signed is not None
    out = (await http.get(f"/api/crs/{child}", headers=sofia)).json()
    assert out["follows"]["cr"] == parent
    assert out["follows"]["version"] == 1
    assert out["follows"]["title"] == "Pay 8%"
    assert out["follows"]["closed_at"] is not None
    after = (await http.get(f"/api/crs/{parent}", headers=sofia)).json()
    [follow_up] = after["followed_by"]
    assert {k: follow_up[k] for k in ("cr", "status", "archived", "open")} == {
        "cr": child, "status": "received", "archived": False, "open": True
    }  # fmt: skip
    assert follow_up["requester"]["display_name"] == "sofia"
    assert follow_up["created_at"]
    assert (follow_up["archived_by"], follow_up["archived_at"]) == (None, None)
    assert after["can_change"] is False
    assert after["change_prefill"] is None
    async with db() as session:  # withdrawing it frees the parent
        await crs.update_cr(session, child, status="withdrawn")
        await session.commit()
    freed = (await http.get(f"/api/crs/{parent}", headers=sofia)).json()
    assert freed["can_change"] is True
    assert (await _change(http, project, parent, sofia))[0] == 202


async def test_change_this_refusals(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, ada = await sign_in(http, "sofia"), await sign_in(http, "ada")
    other = await http.post("/api/projects", json={"name": "Other"}, headers=ada)
    foreign = await _approved(db, other.json()["id"])
    status, body = await _change(http, project, foreign, sofia)
    assert (status, body["type"]) == (422, "unknown_parent")
    assert (await _change(http, project, "CR-9999", sofia))[0] == 422
    pending = await _approved(db, project, signed=False)
    status, body = await _change(http, project, pending, sofia)
    assert (status, body["detail"]) == (
        409,
        f"{pending} isn't approved for development yet: change it there",
    )
    assert (body["type"], body["reason"], body["cr"]) == (
        "not_followable",
        "not_approved",
        pending,
    )  # the web keys on these, never the words
    parent = await _approved(db, project)
    archived = await http.post(f"/api/crs/{parent}/archive", headers=sofia)
    assert archived.status_code == 409  # a finalized CR can't be archived from the app
    async with db() as session:  # as if archived before it was approved
        row = await crs.get_cr(session, parent)
        assert row is not None
        stamp = {"archived_at": datetime.now(UTC), "archived_by": row.owner_id}
        await crs.update_cr(session, parent, **stamp)
        await session.commit()
    status, body = await _change(http, project, parent, sofia)
    assert (status, body["detail"]) == (409, ARCHIVED)


async def test_an_open_or_archived_follow_up_holds_the_parent(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    parent = await _approved(db, project, alone=True)  # approved alone qualifies
    status, body = await _change(http, project, parent, sofia)
    assert status == 202, body
    child = str(body["id"])
    status, body = await _change(http, project, parent, sofia)
    assert (status, body["detail"]) == (409, f"{child} is already changing {parent}")
    assert (
        await http.post(f"/api/crs/{child}/archive", headers=sofia)
    ).status_code == 200
    status, body = await _change(http, project, parent, sofia)
    assert (status, body["detail"]) == (
        409,
        f"{child} is changing {parent} (archived): unarchive it to carry on",
    )
    shown = (await http.get(f"/api/crs/{parent}", headers=sofia)).json()
    [held] = shown["followed_by"]
    assert {k: held[k] for k in ("cr", "status", "archived")} == {
        "cr": child, "status": "on_hold", "archived": True
    }  # fmt: skip
    assert held["archived_by"]["display_name"] == "sofia"  # who archived it, and when
    assert held["archived_at"]
    assert shown["can_change"] is False


async def test_a_follow_up_needs_a_connection(api: Api, db: Sessions) -> None:
    http, project = await start(api, db, connected=False)
    sofia = await sign_in(http, "sofia")
    parent = await _approved(db, project)
    status, body = await _change(http, project, parent, sofia)
    assert (status, body["detail"]) == (409, NOT_CONNECTED)
    async with db() as session:  # rolled back: no follow-up, no event on the parent
        assert await crs.list_follow_ups(session, parent) == []
        events = await crs.list_events(session, parent)
    assert "followed_up" not in [e.type for e in events]


async def test_two_presses_at_once_make_one_follow_up(committed: Sessions) -> None:
    async with committed() as session:
        org, _ = await profile.put_org(session, slug="kestrel", name="Kestrel")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        project = await profile.create_project(session, name="Comp")
        await session.commit()
    assert owner is not None
    parent = await _approved(committed, str(project.id))
    locked = asyncio.Event()

    async def press(first: bool) -> str:
        if not first:
            await locked.wait()
        async with committed() as session:
            cr, _ = await intake.submit(
                session, org.id, project, owner, TEXT, None, follows=parent
            )
            if first:
                locked.set()
                await asyncio.sleep(0.3)  # the second press waits on the lock
            await session.commit()
        return cr.id

    results = await asyncio.gather(press(True), press(False), return_exceptions=True)
    child, refused = results
    assert isinstance(child, str)
    assert isinstance(refused, lineage.NotFollowableError)
    assert str(refused) == f"{child} is already changing {parent}"
    async with committed() as session:
        assert [f.id for f in await crs.list_follow_ups(session, parent)] == [child]
