"""QA for planning on Impact (ADR 0016 §7, amended 25 Nov), against Postgres: what a
model's line items may show (never a list item, a cell, an attr the map doesn't send,
or a formula past its masked excerpt), the states after a re-sync, a dropped line item
and a dropped model, a connection that needs a reconnect, and the same body for every
role that may read Impact (none for a caller who isn't signed in)."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, sign_in, start
from core.cr.snapshot import Link, LinkedArea, LinkedSystem, PlanChoice
from core.db import Session
from core.db.repos import connections, crs, explorations, graph, profile
from core.db.repos import plan as plan_repo
from core.db.testing import Sessions
from core.tests.planning import ITEMS, READS, batch
from inceptiq_sdk import Batch, Node
from inceptiq_sdk.planning import LineItemAttrs, ListAttrs, ListProperty, PlanKind

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MODEL = "w1/comp"
BASIS, RATE, PAYOUT = (f"{MODEL}:line_item/{i}" for i in ("i3", "i4", "i5"))
CANARY_LIST_ITEM = "Zed Canarylistitem"
CANARY_CELL = "CANARYCELL4471"
CANARY_TAIL = "CANARYFORMULATAIL"
CANARY_NOTE = "CANARYSECONDNOTELINE"
CANARY_ATTR = "CANARYATTR"


def _link(version: str = "v3") -> JsonValue:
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
        version=version,
        tier="full",
        areas=[area],
        terms=["credit"],
        terms_dropped=0,
        refs_dropped=0,
    )
    return Link(
        input_hash="h",
        commits={MODEL: version},
        agent_run_id=None,
        systems=[model],
        state="linked",
        at=datetime.now(UTC),
        query_terms=["credits"],
        plan=PlanChoice(
            chosen_by="areas",
            variant=None,
            models=[MODEL],
            items=[PAYOUT, BASIS, RATE],
        ),
    ).model_dump(mode="json")


def _canaried(version: str) -> Batch:
    """The toy model, with a canary in every place Impact must not show: a list item
    in a formula, a cell-like value and every attr the map doesn't send, a formula's
    tail past 80 characters, a note's second line, and a list's properties."""
    plain = batch(MODEL, version)
    attrs = {
        "i5": LineItemAttrs(
            module="CALC Commission",
            formula=f"Basis * Rate * SELECT: Employees.'{CANARY_LIST_ITEM}'",
            format="Number",
            summary=CANARY_CELL,
            code=CANARY_ATTR,
            time_scale=CANARY_ATTR,
            versions=CANARY_ATTR,
            applies_to=[CANARY_ATTR],
        ),
        "i3": LineItemAttrs(
            module="CALC Commission",
            formula="DAT Sales.Amount at Close - DAT Sales.Credit Total"
            + " " * 40
            + "+ 0 * Basis" * 6
            + f" + {CANARY_TAIL}",
            format="Number",
        ),
        "i4": LineItemAttrs(
            module="CALC Commission",
            formula=None,
            format="Number",
            notes=f"set by finance\n{CANARY_NOTE}",
        ),
    }
    nodes = [
        n.model_copy(update={"attrs": attrs[n.ref.rsplit("/", 1)[1]].model_dump()})
        if n.kind == PlanKind.LINE_ITEM and n.ref.rsplit("/", 1)[1] in attrs
        else n
        for n in plain.nodes
    ]
    seen = plain.nodes[0].provenance
    employees = Node(
        kind=PlanKind.LIST,
        ref=f"{MODEL}:list/employees",
        name="Employees",
        attrs=ListAttrs(
            properties=[ListProperty(name=CANARY_ATTR)], item_count=3
        ).model_dump(mode="json"),
        provenance=seen,
    )
    return Batch(nodes=[*nodes, employees], edges=plain.edges)


async def _planning_cr(
    api: Api, db: Sessions, *, loaded: Batch | None = None
) -> tuple[AsyncClient, str, uuid.UUID, uuid.UUID, uuid.UUID]:
    """A project, its one connection holding the model, and a CR whose finished
    exploration chose the model's line items (CR-1067's shape: no code system)."""
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    assert made.status_code == 202, made.text
    cr_id = made.json()["id"]
    pid = uuid.UUID(project)
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        (conn,) = await connections.list_connections(s, pid)
        await _load(s, org.id, pid, conn.id, loaded or _canaried("v3"))
        cr = await crs.get_cr(s, cr_id)
        assert cr is not None
        run = await explorations.start(s, cr.org_id, cr_id)
        await explorations.update_exploration(
            s, run.id, systems=[], impact=[], link=_link()
        )
        await explorations.finish(s, run.id, outcome="ok")
        await s.commit()
    return http, cr_id, org.id, pid, conn.id


async def _load(
    s: Session, org: uuid.UUID, pid: uuid.UUID, conn: uuid.UUID, b: Batch
) -> None:
    await plan_repo.load_batch(
        s,
        org_id=org,
        project_id=pid,
        connection_id=conn,
        system="toy",
        object_=MODEL,
        batch=b,
        observed_at=datetime.now(UTC),
    )


async def _impact(http: AsyncClient, cr_id: str, user: str = "sofia") -> dict[str, Any]:
    got = await http.get(f"/api/crs/{cr_id}/impact", headers=await sign_in(http, user))
    assert got.status_code == 200, got.text
    return got.json()


async def test_no_list_item_cell_attr_or_formula_tail_reaches_impact(
    api: Api, db: Sessions
) -> None:
    http, cr_id, *_ = await _planning_cr(api, db)
    raw = (
        await http.get(f"/api/crs/{cr_id}/impact", headers=await sign_in(http, "val"))
    ).text
    for canary in (
        CANARY_LIST_ITEM,
        "Canarylistitem",
        CANARY_CELL,
        CANARY_TAIL,
        CANARY_NOTE,
        CANARY_ATTR,
    ):
        assert canary not in raw, canary
    (model,) = (await _impact(http, cr_id))["planning"]
    payout, basis, rate = model["items"]
    # The list kept, its item masked.
    assert payout["formula"] == "Basis * Rate * SELECT: Employees"
    assert len(basis["formula"]) == 80  # the masked excerpt, cut at 80
    assert (rate["formula"], rate["notes"]) == (None, "set by finance")  # first line
    assert set(payout) == {
        "ref",
        "module",
        "name",
        "format",
        "formula",
        "notes",
        "rank",
        "areas",
        "in_impact_set",
        "note",
        "reads",
        "read_by",
        "downstream",
        "downstream_modules",
    }  # nothing else of the node: no applies_to, summary, code or time scale
    for touch in model["touches"]:
        assert set(touch) == {"ref", "module", "name", "why"}


@pytest.mark.xfail(
    strict=True,
    reason="D4, a follow-up (raised with the "
    "user): model_map.masked only drops dot-qualified list items, so a list item named "
    'in a string literal (FINDITEM, ITEM() = "...") shows on Impact as it already goes '
    "to the Linker. Masking every quoted string could hide useful text.",
)
async def test_a_list_item_in_a_string_literal_is_masked_too(
    api: Api, db: Sessions
) -> None:
    plain = batch(MODEL, "v3")
    literal = LineItemAttrs(
        module="CALC Commission",
        formula=f'IF ITEM(Employees) = FINDITEM(Employees, "{CANARY_LIST_ITEM}") THEN Basis * Rate ELSE 0',
        format="Number",
    ).model_dump()
    nodes = [
        n.model_copy(update={"attrs": literal}) if n.ref == PAYOUT else n
        for n in plain.nodes
    ]
    http, cr_id, *_ = await _planning_cr(
        api, db, loaded=Batch(nodes=nodes, edges=plain.edges)
    )
    raw = (
        await http.get(f"/api/crs/{cr_id}/impact", headers=await sign_in(http, "val"))
    ).text
    assert CANARY_LIST_ITEM not in raw


async def test_impact_is_the_same_for_every_role_and_none_without_a_sign_in(
    api: Api, db: Sessions
) -> None:
    http, cr_id, *_ = await _planning_cr(api, db)
    bodies = {u: await _impact(http, cr_id, u) for u in ("ada", "sofia", "val")}
    assert bodies["ada"] == bodies["sofia"] == bodies["val"]
    assert len(bodies["val"]["planning"][0]["items"]) == 3
    http.cookies.clear()  # the sign-ins' session cookie
    assert (await http.get(f"/api/crs/{cr_id}/impact")).status_code == 401
    other = await http.get(
        "/api/crs/CR-9999/impact", headers=await sign_in(http, "val")
    )
    assert other.status_code == 404


async def test_a_resync_is_stale_and_reads_the_line_items_as_they_are_now(
    api: Api, db: Sessions
) -> None:
    http, cr_id, org, pid, conn = await _planning_cr(api, db)
    async with db() as s:
        renamed = [(i, m, "Payout Now" if i == "i5" else n, f) for i, m, n, f in ITEMS]
        await _load(s, org, pid, conn, batch(MODEL, "v4", items=renamed))
        await s.commit()
    (model,) = (await _impact(http, cr_id))["planning"]
    assert (model["state"], model["version"], model["latest_version"]) == (
        "stale",
        "v3",
        "v4",
    )
    assert [i["name"] for i in model["items"]] == ["Payout Now", "Basis", "Rate"]


async def test_a_dropped_line_item_leaves_the_list_and_the_order_holds(
    api: Api, db: Sessions
) -> None:
    http, cr_id, org, pid, conn = await _planning_cr(api, db)
    async with db() as s:
        kept = [it for it in ITEMS if it[0] != "i3"]
        reads = [(a, b) for a, b in READS if "i3" not in (a, b)]
        await _load(s, org, pid, conn, batch(MODEL, "v4", items=kept, reads=reads))
        await s.commit()
    body = await _impact(http, cr_id)
    (model,) = body["planning"]
    assert model["state"] == "stale"
    assert [i["ref"] for i in model["items"]] == [PAYOUT, RATE]
    assert [i["rank"] for i in model["items"]] == [1, 2]
    (area,) = body["areas"]
    assert area["line_items"] == []  # its one line item is gone


async def test_a_dropped_model_is_removed_and_names_no_connection(
    api: Api, db: Sessions
) -> None:
    http, cr_id, _, pid, _ = await _planning_cr(api, db)
    async with db() as s:
        assert await graph.delete_object(s, pid, "toy", MODEL) > 0
        await s.commit()
    body = await _impact(http, cr_id)
    (model,) = body["planning"]
    assert (model["state"], model["items"], model["touches"]) == ("removed", [], [])
    assert (model["connection_id"], model["system"], model["latest_version"]) == (
        None,
        None,
        None,
    )
    assert model["label"] == "Comp Model"  # still named as the map named it
    assert body["unavailable"] is None


async def test_removed_with_the_model_still_held_matches_the_schema_docs(
    api: Api, db: Sessions
) -> None:
    http, cr_id, org, pid, conn = await _planning_cr(api, db)
    async with db() as s:
        kept = [it for it in ITEMS if it[0] not in ("i3", "i4", "i5")]
        reads = [(a, b) for a, b in READS if not {a, b} & {"i3", "i4", "i5"}]
        await _load(s, org, pid, conn, batch(MODEL, "v4", items=kept, reads=reads))
        await s.commit()
    (model,) = (await _impact(http, cr_id))["planning"]
    assert model["state"] == "removed"
    assert (model["connection_id"], model["latest_version"]) == (None, None)


async def test_a_connection_that_needs_a_reconnect_still_shows_its_reading(
    api: Api, db: Sessions
) -> None:
    http, cr_id, _, _, conn = await _planning_cr(api, db)
    before = await _impact(http, cr_id)
    async with db() as s:
        await connections.mark_needs_reconnect(s, conn, "token revoked")
        await s.commit()
    after = await _impact(http, cr_id)
    # The snapshot as read; the connection page is where a reconnect is asked for.
    assert after == before
    assert after["planning"][0]["state"] == "done"
