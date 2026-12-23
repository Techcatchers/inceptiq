"""``GET /crs/{id}/impact`` on a planning-only project (ADR 0016 §7, amended 25 Nov),
against Postgres: a stored model and an exploration that chose its line items (as
CR-1067's did, no code system) show the model, its line items by ref in the stored
order and its area, with nothing said about code; the CR page's ``impact`` agrees and
Responsible still reads code only."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, sign_in, start
from core.api.tests.test_sync_route import planning_toy
from core.cr.snapshot import Link, LinkedArea, LinkedSystem, PlanChoice
from core.db.repos import connections, crs, explorations, profile
from core.db.repos import plan as plan_repo
from core.db.testing import Sessions
from core.tests.planning import batch

__all__ = ["planning_toy"]  # a fixture: the toy re-labelled a planning integration
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("planning_toy"),
]
MODEL = "w1/comp"
BASIS, PAYOUT = f"{MODEL}:line_item/i3", f"{MODEL}:line_item/i5"


def _link() -> JsonValue:
    area = LinkedArea(
        n=0,
        label="Netting credits",
        refs=["Comp Model / CALC Commission / Basis"],
        why="It nets the credits.",
        resolved=[BASIS],
    )
    model = LinkedSystem(
        kind="planning",
        object=MODEL,
        label="Comp Model",
        version="v3",
        tier="full",
        areas=[area],
        terms=["credit"],
        terms_dropped=0,
        refs_dropped=0,
    )
    return Link(
        input_hash="h",
        commits={MODEL: "v3"},
        agent_run_id=None,
        systems=[model],
        state="linked",
        at=datetime.now(UTC),
        query_terms=["credits"],
        plan=PlanChoice(
            chosen_by="areas", variant=None, models=[MODEL], items=[PAYOUT, BASIS]
        ),
    ).model_dump(mode="json")


async def test_a_planning_exploration_shows_on_impact(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    assert made.status_code == 202, made.text
    cr_id = made.json()["id"]
    before = (await http.get(f"/api/crs/{cr_id}/impact", headers=sofia)).json()
    # The tab's shape is known before any exploration: no code-shaped first paint.
    assert (before["state"], before["kinds_connected"]) == ("not_started", ["planning"])
    pid = uuid.UUID(project)
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        (conn,) = await connections.list_connections(s, pid)
        await plan_repo.load_batch(
            s,
            org_id=org.id,
            project_id=pid,
            connection_id=conn.id,
            system="toy",
            object_=MODEL,
            batch=batch(MODEL, "v3"),
            observed_at=datetime.now(UTC),
        )
        cr = await crs.get_cr(s, cr_id)
        assert cr is not None
        run = await explorations.start(s, cr.org_id, cr_id)
        await explorations.update_exploration(
            s, run.id, systems=[], impact=[], link=_link()
        )
        await explorations.finish(s, run.id, outcome="ok")
        await s.commit()
    body = (await http.get(f"/api/crs/{cr_id}/impact", headers=sofia)).json()
    assert (body["unavailable"], body["kinds_connected"]) == (None, ["planning"])
    assert (body["systems"], body["files"], body["size"]) == ([], [], None)
    (model,) = body["planning"]
    assert (model["label"], model["version"], model["state"]) == (
        "Comp Model",
        "v3",
        "done",
    )
    assert model["connection_id"] == str(conn.id)
    assert [i["ref"] for i in model["items"]] == [PAYOUT, BASIS]
    assert [i["areas"] for i in model["items"]] == [[], [0]]
    assert model["size"] is None  # no reading yet
    (area,) = body["areas"]
    assert (area["kinds"], area["line_items"], area["state"]) == (
        ["planning"],
        [BASIS],
        "not_read",
    )
    assert model["areas"] == [{"n": 0, "state": "not_read"}]
    assert model["rereading"] is False
    page = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert page["unavailable"]["impact"] is None
    assert page["unavailable"]["responsible"] == "no_code_connection"
