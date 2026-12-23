"""Requests' list, against Postgres:
each scope per person and app role (visibility as before), the tab counts, the sort by
the row's own time (the created-at bug), the filters and facets, the search over each
field with ``ILIKE`` wildcards taken literally, paging, and the 422s."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.db.repos import crs, profile
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

AT = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
KEY = "REQ-7"


async def _cr(
    db: Sessions,
    project: str,
    owner: str,
    title: str,
    text: str,
    *,
    hours: float,
    status: str = "awaiting_answers",
    key: str | None = None,
) -> str:
    """A CR whose stage time is its ``status_at``: ``hours`` after ``AT``."""
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        people = {p.login: p for p in await profile.list_people(session, org.id)}
        made = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=uuid.UUID(project),
            owner_id=people[owner].id,
            title=title,
            text=text,
            status=status,
            idempotency_key=None,
            external=("acme", key, f"https://example.test/browse/{key}")
            if key
            else None,
        )
        await session.commit()
    return made.id


async def _at(db: Sessions, cr_id: str, hours: float, **changes: object) -> None:
    async with db() as session:
        await crs.update_cr(
            session,
            cr_id,
            status_at=AT + timedelta(hours=hours),
            **changes,  # pyright: ignore[reportArgumentType]
        )
        await session.commit()


@dataclass(frozen=True)
class World:
    http: AsyncClient
    project: str
    ids: dict[str, str]
    """``first`` and ``second`` (Sofia's open ones, raised in this order, the first
    moved last), ``done``, ``gone`` (archived) and ``theirs`` (Ada's, asking Finance)."""
    who: dict[str, dict[str, str]]


async def _world(api: Api, db: Sessions) -> World:
    http, project = await start(api, db)
    who = {u: await sign_in(http, u) for u in ("sofia", "lena", "ada", "val")}
    first = await _cr(
        db, project, "sofia", "Commission on renewals", TEXT, hours=0, key=KEY
    )
    second = await _cr(
        db, project, "sofia", "Quota relief", "Relief for reps on leave.", hours=0
    )
    theirs = await _cr(
        db,
        project,
        "ada",
        "Finance accruals",
        "Accrue it monthly.",
        hours=0,
        status="received",
    )
    done = await _cr(
        db, project, "sofia", "Old plan", "Done.", hours=0, status="approved_for_dev"
    )
    gone = await _cr(db, project, "sofia", "Dropped idea", "Archived.", hours=0)
    await plant(db, theirs, [("comp.policy.by", "Finance")])
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        people = await profile.list_people(session, org.id)
    sofia = next(p for p in people if p.login == "sofia")
    await _at(db, first, 2)
    await _at(db, second, 1)
    await _at(db, theirs, 3)
    await _at(db, done, 0.5)
    await _at(db, gone, 4, archived_at=AT, archived_by=sofia.id)
    ids = {
        "first": first,
        "second": second,
        "theirs": theirs,
        "done": done,
        "gone": gone,
    }
    return World(http, project, ids, who)


async def _get(
    http: AsyncClient, project: str, headers: dict[str, str], **params: str | int
) -> Any:
    got = await http.get(f"/api/projects/{project}/crs", params=params, headers=headers)
    assert got.status_code == 200, got.text
    return got.json()


def _ids(body: Any) -> list[str]:
    return [r["id"] for r in body["rows"]]


async def test_each_scope_per_person_and_role(api: Api, db: Sessions) -> None:
    world = await _world(api, db)
    http, project, w = world.http, world.project, world.ids
    sofia, lena, ada, val = (world.who[u] for u in ("sofia", "lena", "ada", "val"))
    mine = await _get(http, project, sofia)  # Home's Recent: scope all
    assert _ids(mine) == [w["theirs"], w["first"], w["second"], w["done"]]
    assert mine["total"] == 4
    assert set(mine["counts"].values()) == {0}  # Recent never shows tabs
    tabbed = await _get(http, project, sofia, scope="mine")
    assert tabbed["counts"] == {"mine": 2, "involved": 0, "completed": 1, "archived": 1}
    assert _ids(await _get(http, project, sofia, scope="mine")) == [
        w["first"],
        w["second"],
    ]
    assert _ids(await _get(http, project, sofia, scope="involved")) == []
    assert _ids(await _get(http, project, sofia, scope="completed")) == [w["done"]]
    assert _ids(await _get(http, project, sofia, scope="archived")) == [w["gone"]]
    involved = await _get(http, project, lena, scope="involved")
    (row,) = involved["rows"]
    assert (row["id"], row["raised_by"]["display_name"]) == (w["theirs"], "ada")
    assert row["needs_you"] is True  # Lena is asked
    assert row["stage"]["waiting_on"] == [{"kind": "you", "id": None, "name": "you"}]
    assert involved["needs_you"] == 1
    assert involved["counts"] == {
        "mine": 0,
        "involved": 1,
        "completed": 0,
        "archived": 0,
    }
    for viewer in (val, ada):  # an app role never adds a request to a tab
        assert _ids(await _get(http, project, viewer, scope="involved")) == []
        assert len(_ids(await _get(http, project, viewer))) == 4
    assert _ids(await _get(http, project, ada, scope="mine")) == [w["theirs"]]
    assert _ids(await _get(http, project, val, scope="archived")) == []


async def test_updated_is_the_order_and_the_rows_time(api: Api, db: Sessions) -> None:
    """The 26 Nov bug: the list was ordered by when each was raised while the row
    showed its stage's time. Sofia's first request moved last, so it leads now."""
    world = await _world(api, db)
    http, project, w = world.http, world.project, world.ids
    sofia = world.who["sofia"]
    body = await _get(http, project, sofia, scope="mine")
    assert _ids(body) == [w["first"], w["second"]]
    times = [r["updated_at"] for r in body["rows"]]
    assert times == sorted(times, reverse=True)
    assert all(r["updated_at"] == r["status_at"] for r in body["rows"])
    assert _ids(await _get(http, project, sofia, scope="mine", sort="created")) == [
        w["second"],
        w["first"],
    ]
    asc = await _get(http, project, sofia, scope="mine", sort="updated_asc")
    assert _ids(asc) == [w["second"], w["first"]]
    paged = await _get(http, project, sofia, limit=2, offset=1)
    assert (_ids(paged), paged["total"]) == ([w["first"], w["second"]], 4)


async def test_filters_and_facets(api: Api, db: Sessions) -> None:
    world = await _world(api, db)
    http, project, w = world.http, world.project, world.ids
    sofia = world.who["sofia"]
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        finance = await department_named(session, org.id, "Finance")
    body = await _get(http, project, sofia)
    assert {"id": f"department:{finance}", "label": "Finance", "count": 1} in body[
        "facets"
    ]["waiting"]
    raised = {f["name"]: f["count"] for f in body["facets"]["raised_by"]}
    assert raised == {"ada": 1, "sofia": 3}
    waiting = await _get(http, project, sofia, waiting=f"department:{finance}")
    assert (_ids(waiting), waiting["total"]) == ([w["theirs"]], 1)
    ada_id = next(f["id"] for f in body["facets"]["raised_by"] if f["name"] == "ada")
    assert _ids(await _get(http, project, sofia, raised_by=ada_id)) == [w["theirs"]]
    needs = await _get(http, project, sofia, scope="mine", needs_you="true")
    assert _ids(needs) == [w["first"], w["second"]]  # LOGIQ unsure: her edit


@pytest.mark.parametrize(
    ("q", "expected", "field"),
    [
        ("renewals", ["first"], None),
        ("REQ-7", ["first"], "external_key"),
        ("req-7", ["first"], "external_key"),
        ("REQ", [], None),  # a key matches exactly
        ("customer credits", ["first"], "text"),
        ("relief LEAVE", ["second"], "text"),
        ("ada", ["theirs"], "owner"),
        ("%", ["first"], "text"),  # "8%": a literal percent, not every row
        ("_", [], None),
        ("nothing-like-this", [], None),
    ],
)
async def test_search_over_each_field(
    api: Api, db: Sessions, q: str, expected: list[str], field: str | None
) -> None:
    world = await _world(api, db)
    w = world.ids
    body = await _get(world.http, world.project, world.who["sofia"], q=q)
    assert _ids(body) == [w[e] for e in expected]
    for row in body["rows"]:
        assert (row["match"]["field"] if row["match"] else None) == field


async def test_search_by_id_with_or_without_cr(api: Api, db: Sessions) -> None:
    world = await _world(api, db)
    http, project, w = world.http, world.project, world.ids
    sofia = world.who["sofia"]
    number = w["second"].removeprefix("CR-")
    for q in (w["second"], number, f"cr{number}", f"cr-{number}"):
        body = await _get(http, project, sofia, q=q)
        assert _ids(body) == [w["second"]], q
        assert body["rows"][0]["match"] is None
    counted = await _get(http, project, sofia, q="relief", scope="completed")
    assert (_ids(counted), counted["counts"]) == (
        [],
        {"mine": 1, "involved": 0, "completed": 0, "archived": 0},
    )
    dropped = await _get(http, project, sofia, q="dropped", scope="mine")
    assert (_ids(dropped), dropped["counts"]["archived"]) == ([], 1)


@pytest.mark.parametrize(
    "params",
    [
        {"scope": "everything"},
        {"sort": "newest"},
        {"waiting": "you"},
        {"waiting": "department:finance"},
        {"waiting": "team:3f2b9c1e-0000-4000-8000-000000000000"},
        {"raised_by": "sofia"},
        {"needs_you": "maybe"},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"q": "x" * 201},
        {"q": "a\x00b"},
    ],
)
async def test_unknown_values_are_a_422(
    api: Api, db: Sessions, params: dict[str, str | int]
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    got = await http.get(f"/api/projects/{project}/crs", params=params, headers=sofia)
    assert got.status_code == 422, got.text
