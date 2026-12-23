"""QA for Requests' list, against
Postgres: visibility with canary requests seen by one or two people only (rows, counts,
totals, the toggle's count, facets and snippets, as the requester, an asked person, an
admin, a viewer and an unrelated editor); filters and facets following each other; and
paging while a request arrives (search: test_request_search_qa). Their defects were
fixed on 26 Nov; each test now holds the fix."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from core.api.auth.tests.support import settings
from core.api.tests.conftest import Api
from core.api.tests.test_crs import grant_roles, plant
from core.db.repos import crs, profile
from core.db.testing import Sessions, connect, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

USERS = {
    "ada": {"password": "a-pw", "role": "admin"},
    "sofia": {"password": "s-pw", "role": "editor"},
    "lena": {"password": "l-pw", "role": "editor"},
    "omar": {"password": "o-pw", "role": "editor"},
    "val": {"password": "v-pw", "role": "viewer"},
    "nora": {"password": "n-pw", "role": "editor"},
}
SIGNS_OFF = {"lena": ["Finance"], "omar": ["Legal"]}
"""Lena signs off for Finance, Omar for Legal; Nora is in no department."""
SCOPES = ("all", "mine", "involved", "completed", "archived")
SECRET = "Zebracanary"
WORDS = "quokkaword hidden in the request's own text"


AT = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)


async def qa_cr(
    db: Sessions,
    project: str,
    owner: str,
    title: str,
    text: str,
    *,
    hours: float,
    status: str = "awaiting_answers",
) -> str:
    del hours  # the stage time is set by _at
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
        )
        await session.commit()
    return made.id


async def qa_at(db: Sessions, cr_id: str, hours: float, **changes: object) -> None:
    async with db() as session:
        await crs.update_cr(
            session,
            cr_id,
            status_at=AT + timedelta(hours=hours),
            **changes,  # pyright: ignore[reportArgumentType]
        )
        await session.commit()


def qa_ids(body: Any) -> list[str]:
    return [r["id"] for r in body["rows"]]


async def qa_sign_in(http: AsyncClient, user: str) -> dict[str, str]:
    got = await http.post(
        "/api/auth/login",
        json={"username": user, "password": USERS[user]["password"]},
    )
    assert got.status_code == 200, got.text
    return {"Authorization": f"Bearer {got.json()['token']}"}


async def qa_start(api: Api, db: Sessions) -> tuple[AsyncClient, str, dict[str, Any]]:
    http = await api(settings(ui_auth_users_json=USERS))
    who = {u: await qa_sign_in(http, u) for u in USERS}
    org = {"slug": "kestrel", "name": "Kestrel"}
    assert (await http.put("/api/org", json=org, headers=who["ada"])).status_code == 200
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=who["ada"])
    project = made.json()["id"]
    await grant_roles(http, who["ada"], project, SIGNS_OFF)
    async with db() as session:
        await connect(session, uuid.UUID(project))
        await session.commit()
    return http, project, who


async def qa_people(db: Sessions) -> dict[str, uuid.UUID]:
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        return {p.login: p.id for p in await profile.list_people(session, org.id)}


async def qa_list(
    http: AsyncClient, project: str, headers: dict[str, str], **params: str | int
) -> Any:
    got = await http.get(f"/api/projects/{project}/crs", params=params, headers=headers)
    assert got.status_code == 200, got.text
    return got.json()


def qa_says(body: Any, *needles: str) -> list[str]:
    """Every needle the body mentions anywhere: rows, snippets, facets."""
    flat = str(body).casefold()
    return [n for n in needles if n.casefold() in flat]


async def test_canaries_reveal_nothing_to_anyone_who_cannot_see_them(
    api: Api, db: Sessions
) -> None:
    """Two archived canaries: Sofia's own (nobody else involved) and Ada's that asks
    Legal (Omar). An archived request is on the Archived tab only, for its requester and
    whoever it involves. Everyone else: no row, count, total, toggle count, facet entry
    or snippet, by its words, its text, its ID or its number."""
    http, project, who = await qa_start(api, db)
    people = await qa_people(db)
    own = await qa_cr(db, project, "sofia", f"{SECRET} payroll", WORDS, hours=0)
    legal = await qa_cr(
        db,
        project,
        "ada",
        f"{SECRET} legal hold",
        f"{WORDS} too",
        hours=0,
        status="received",
    )
    await plant(db, legal, [("comp.policy.by", "Legal")])
    control = await qa_cr(db, project, "sofia", "Open control", "Seen by all.", hours=0)
    await qa_at(db, own, 1, archived_at=AT, archived_by=people["sofia"])
    await qa_at(db, legal, 2, archived_at=AT, archived_by=people["ada"])
    await qa_at(db, control, 3)
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        legal_id = str(await department_named(session, org.id, "Legal"))
    sees = {"sofia": {own}, "ada": {legal}, "omar": {legal}}
    hits = {
        SECRET: {own, legal},
        "quokkaword": {own, legal},
        own: {own},
        own.removeprefix("CR-"): {own},
        legal: {legal},
    }
    for user in USERS:
        visible = sees.get(user, set())
        for q, hit in hits.items():
            for scope in SCOPES:
                body = await qa_list(http, project, who[user], q=q, scope=scope)
                found = hit & visible
                expected = sorted(found) if scope == "archived" else []
                where = (user, q, scope)
                assert sorted(qa_ids(body)) == expected, where
                assert body["total"] == len(expected), where
                assert body["counts"] == {
                    "mine": 0,
                    "involved": 0,
                    "completed": 0,
                    "archived": len(found) if scope != "all" else 0,
                }, where  # Home's Recent counts no tabs
                if not visible:
                    assert body["needs_you"] == 0, where
                    assert body["facets"] == {"waiting": [], "raised_by": []}, where
                    assert qa_says(body, SECRET, "quokkaword") == [], where
        # No list, unsearched, names Legal (only the canary involves it) to the others.
        if legal in visible:
            continue
        for scope in SCOPES:
            body = await qa_list(http, project, who[user], scope=scope)
            waiting_ids = [f["id"] for f in body["facets"]["waiting"]]
            assert f"department:{legal_id}" not in waiting_ids, (user, scope)
            assert legal not in qa_ids(body), (user, scope)
            if not visible:
                assert qa_says(body, SECRET, "quokkaword", "legal") == [], (user, scope)
    # The control: an open request is on Home's Recent for every member (today's rule).
    for user in USERS:
        body = await qa_list(http, project, who[user], q="control")
        assert qa_ids(body) == [control], user


async def test_an_asked_person_sees_it_and_the_unrelated_do_not(
    api: Api, db: Sessions
) -> None:
    """Ada's open request asks Finance (Lena): Lena's Involved tab holds it, with its
    snippet; Nora (no department), Val (a viewer) and Omar (Legal) never have it on
    Involved, nor in its count, whatever they search."""
    http, project, who = await qa_start(api, db)
    asks = await qa_cr(
        db,
        project,
        "ada",
        "Accruals",
        "Accrue the bonus monthly, per rep.",
        hours=0,
        status="received",
    )
    await plant(db, asks, [("comp.policy.by", "Finance")])
    lena = await qa_list(http, project, who["lena"], scope="involved", q="monthly")
    assert qa_ids(lena) == [asks]
    assert lena["rows"][0]["match"]["field"] == "text"
    assert "monthly" in lena["rows"][0]["match"]["snippet"]
    assert (lena["needs_you"], lena["counts"]["involved"]) == (1, 1)
    for user in ("nora", "val", "omar", "sofia"):
        for q in ("monthly", "accruals", "ada", asks):
            body = await qa_list(http, project, who[user], scope="involved", q=q)
            assert (qa_ids(body), body["total"], body["counts"]["involved"]) == (
                [],
                0,
                0,
            ), (user, q)
            assert body["needs_you"] == 0
            assert body["facets"] == {"waiting": [], "raised_by": []}


# -- filters, facets and counts ------------------------------------------------------


async def test_facets_follow_the_other_filters_and_leave_out_zero(
    api: Api, db: Sessions
) -> None:
    """Completed holds Sofia's two and Ada's one, each asking Finance or Legal; Lena
    and Omar are each in one. Raised by's counts follow Waiting on and the toggle;
    Waiting on's follow Raised by; an option no row holds is left out."""
    http, project, who = await qa_start(api, db)
    people = await qa_people(db)
    fin = await qa_cr(
        db, project, "sofia", "Finance one", "Text.", hours=0, status="received"
    )
    leg = await qa_cr(
        db, project, "sofia", "Legal one", "Text.", hours=0, status="received"
    )
    ada = await qa_cr(
        db, project, "ada", "Ada asks finance", "Text.", hours=0, status="received"
    )
    await plant(db, fin, [("comp.policy.by", "Finance")])
    await plant(db, leg, [("comp.policy.by", "Legal")])
    await plant(db, ada, [("comp.policy.by", "Finance")])
    for n, i in enumerate((fin, leg, ada)):
        await qa_at(db, i, n)
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        finance = f"department:{await department_named(session, org.id, 'Finance')}"
        legal = f"department:{await department_named(session, org.id, 'Legal')}"
    # Val (viewer, involved in nothing) on Home's Recent: every open request.
    body = await qa_list(http, project, who["val"])
    waiting = {f["id"]: f["count"] for f in body["facets"]["waiting"]}
    assert waiting == {finance: 2, legal: 1}
    raised = {f["name"]: f["count"] for f in body["facets"]["raised_by"]}
    assert raised == {"ada": 1, "sofia": 2}
    # Waiting on Legal: Raised by follows it, and Ada (0 there) is left out.
    body = await qa_list(http, project, who["val"], waiting=legal)
    assert qa_ids(body) == [leg]
    assert [(f["name"], f["count"]) for f in body["facets"]["raised_by"]] == [
        ("sofia", 1)
    ]
    # Its own facet doesn't follow itself: Finance still offers 2.
    waiting = {f["id"]: f["count"] for f in body["facets"]["waiting"]}
    assert waiting == {finance: 2, legal: 1}
    # Raised by Ada: Waiting on follows it; Legal (0 there) is left out.
    body = await qa_list(http, project, who["val"], raised_by=str(people["ada"]))
    assert {f["id"]: f["count"] for f in body["facets"]["waiting"]} == {finance: 1}
    # An unknown person or department: a valid shape, nothing listed, no error.
    nobody = await qa_list(http, project, who["val"], raised_by=str(uuid.uuid4()))
    assert (nobody["rows"], nobody["total"]) == ([], 0)
    gone = await qa_list(
        http, project, who["val"], waiting=f"department:{uuid.uuid4()}"
    )
    assert (gone["rows"], gone["total"]) == ([], 0)


async def test_waiting_kinds_agent_person_and_department(
    api: Api, db: Sessions
) -> None:
    """A request LOGIQ is reading waits on the agent; Sofia's own waiting on her edit
    reads as her name to someone else, and ``you`` (the toggle, not a facet) to her."""
    http, project, who = await qa_start(api, db)
    people = await qa_people(db)
    running = await qa_cr(
        db, project, "sofia", "Being read", "Text.", hours=0, status="received"
    )
    unsure = await qa_cr(db, project, "sofia", "Unsure", "Text.", hours=0)
    await qa_at(db, running, 1)
    await qa_at(db, unsure, 0)
    body = await qa_list(http, project, who["val"])
    facets = {f["id"]: (f["label"], f["count"]) for f in body["facets"]["waiting"]}
    assert facets.get("agent") == ("An agent working", 1), facets
    agent = await qa_list(http, project, who["val"], waiting="agent")
    assert qa_ids(agent) == [running]
    person = f"person:{people['sofia']}"
    assert facets.get(person) == ("sofia", 1), facets
    assert qa_ids(await qa_list(http, project, who["val"], waiting=person)) == [unsure]
    # To Sofia herself it's "you": the toggle, never a Waiting on option.
    mine = await qa_list(http, project, who["sofia"], scope="mine")
    assert all(f["id"] != person for f in mine["facets"]["waiting"])
    assert mine["needs_you"] == 1
    upper = await qa_list(
        http, project, who["val"], waiting=person.upper().replace("PERSON", "person")
    )
    assert qa_ids(upper) == [unsure]


async def test_needs_you_counts_the_tab_as_searched(api: Api, db: Sessions) -> None:
    """Lena is asked on two of Ada's: the toggle's count follows the search, not
    Waiting on, Raised by or the toggle itself."""
    http, project, who = await qa_start(api, db)
    one = await qa_cr(
        db, project, "ada", "Bonus pool", "Monthly bonus.", hours=0, status="received"
    )
    two = await qa_cr(
        db, project, "ada", "Bonus cap", "Quarterly cap.", hours=0, status="received"
    )
    await plant(db, one, [("comp.policy.by", "Finance")])
    await plant(db, two, [("comp.policy.by", "Finance")])
    lena = who["lena"]
    assert (await qa_list(http, project, lena, scope="involved"))["needs_you"] == 2
    searched = await qa_list(http, project, lena, scope="involved", q="monthly")
    assert (searched["needs_you"], qa_ids(searched)) == (1, [one])
    toggled = await qa_list(
        http,
        project,
        lena,
        scope="involved",
        needs_you="true",
        raised_by=str(uuid.uuid4()),
    )
    assert (toggled["needs_you"], toggled["total"]) == (2, 0)


async def test_a_page_is_a_slice_of_the_order_as_it_is_now(
    api: Api, db: Sessions
) -> None:
    """Offset paging promises a stable, total order (ties by ID), each page a slice of
    the whole list when it's asked, and no row skipped when one arrives on top. A row
    can repeat across pages then: the web de-duplicates by ID."""
    http, project, who = await qa_start(api, db)
    made: list[str] = []
    for n in range(3):
        cr = await qa_cr(db, project, "sofia", f"Paged {n}", "Text.", hours=0)
        await qa_at(db, cr, n)
        made.append(cr)
    sofia = who["sofia"]
    first = await qa_list(http, project, sofia, scope="mine", limit=2, offset=0)
    late = await qa_cr(db, project, "sofia", "Arrives mid-paging", "Text.", hours=0)
    await qa_at(db, late, 9)
    second = await qa_list(http, project, sofia, scope="mine", limit=2, offset=2)
    whole = await qa_list(http, project, sofia, scope="mine")
    assert qa_ids(second) == qa_ids(whole)[2:4]
    assert qa_ids(whole) == [late, *reversed(made)]
    assert set(made) <= set(qa_ids(first) + qa_ids(second))  # nothing skipped


async def test_sorts_tie_by_id_newest_first(api: Api, db: Sessions) -> None:
    """Three rows at the same stage time and no risk: every sort ties by ID, newest
    first, so paging is stable."""
    http, project, who = await qa_start(api, db)
    made = [
        await qa_cr(db, project, "sofia", f"Tie {n}", "Text.", hours=0)
        for n in range(3)
    ]
    for cr in made:
        await qa_at(db, cr, 1)
    newest_first = sorted(made, key=lambda i: int(i[3:]), reverse=True)
    for sort in ("updated", "updated_asc", "risk"):
        body = await qa_list(http, project, who["sofia"], scope="mine", sort=sort)
        assert qa_ids(body) == newest_first, sort
    # Paging by one walks the same order with no gap.
    walked = [
        qa_ids(
            await qa_list(http, project, who["sofia"], scope="mine", limit=1, offset=o)
        )[0]
        for o in range(3)
    ]
    assert walked == newest_first
