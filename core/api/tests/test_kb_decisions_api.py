"""The Knowledge base's decisions (ADR 0017 §2, §5) against Postgres: the org-wide list
with its filters and pages, one decision's holders and history, and retire with its
idempotency and refusals. A held decision stays held; a new question on its key is
asked again (``test_retired_holders.py`` covers the CR's side)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.db.cr_rows import NewDecision, NewQuestion
from core.db.repos import crs, decisions, profile, questions
from core.db.testing import Sessions
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
KEY = "commission.basis.customer_credits"
T0 = datetime(2026, 10, 1, tzinfo=UTC)
URL = "/api/kb/decisions"


@dataclass(frozen=True)
class Seed:
    http: AsyncClient
    ada: dict[str, str]
    project: str
    open_cr: str
    reusing_cr: str


async def _cr(db: Sessions, project: str, status: str) -> str:
    async with db() as s:
        org = await profile.get_org(s)
        owner = await profile.ensure_person(
            s, login="sofia", app_role="editor", seen=True
        )
        assert org is not None
        assert owner is not None
        cr = await crs.create_cr(
            s,
            org_id=org.id,
            project_id=uuid.UUID(project),
            owner_id=owner.id,
            title=f"A request {status}",
            text="Pay 8% commission on closed deals.",
            status=status,
            idempotency_key=None,
        )
        await s.commit()
    return cr.id


async def _decide(
    db: Sessions,
    did: str,
    *,
    key: str = KEY,
    cr_id: str | None,
    status: str = "confirmed",
    days: int,
    scope: dict[str, object] | None = None,
) -> None:
    async with db() as s:
        org = await profile.get_org(s)
        lena = await profile.ensure_person(
            s, login="lena", app_role="editor", seen=True
        )
        assert org is not None
        assert lena is not None
        new = NewDecision(
            key=key,
            scope=scope or {},  # pyright: ignore[reportArgumentType]
            value=f"value of {did}",
            department_id=None,
            decided_by=lena.id,
            cr_id=cr_id,
            status=status,
        )
        await decisions.add_decision(s, org.id, new, decision_id=did)
        await decisions.set_decided_at(s, did, T0 + timedelta(days=days))
        await s.commit()


async def _hold(db: Sessions, cr_id: str, did: str, status: str) -> None:
    async with db() as s:
        cr = await crs.get_cr(s, cr_id)
        assert cr is not None
        await questions.add_question(
            s,
            cr.org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key=KEY,
                scope={},
                text="Do credits reduce the basis?",
                detector="vague",
                why="It changes the payout.",
                blocking=True,
                options=[],
                department_id=None,
                routed_to=[],
                routing_reason="test",
                status=status,
                decision_id=did,
            ),
        )
        await s.commit()


async def seed(api: Api, db: Sessions) -> Seed:
    """D-0300 decided on an open CR and reused by another; D-0301 later on the key
    (a seeded CR: no project); D-0302 stated; D-0303 superseded; D-0304 earlier;
    D-0305 another key; D-0306 later but with a scope that doesn't overlap; D-0307
    disputed."""
    http, project = await start(api, db)
    open_cr = await _cr(db, project, "in_business_review")
    reusing = await _cr(db, project, "awaiting_answers")
    done = await _cr(db, project, "approved_for_dev")
    await _decide(db, "D-0300", cr_id=open_cr, days=5, scope={"region": "EU"})
    await _decide(db, "D-0301", cr_id="CR-0991", days=9)
    await _decide(db, "D-0302", cr_id=open_cr, status="stated", days=6)
    await _decide(db, "D-0303", cr_id=done, status="superseded", days=1)
    await _decide(db, "D-0304", cr_id=done, days=2)
    await _decide(db, "D-0305", key="crm.deal.amount", cr_id=None, days=7)
    await _decide(db, "D-0306", cr_id=None, days=8, scope={"region": "US"})
    await _decide(db, "D-0307", key="crm.split", cr_id=None, status="disputed", days=3)
    await _hold(db, open_cr, "D-0300", "confirmed")
    await _hold(db, reusing, "D-0300", "reused")
    await _hold(db, done, "D-0304", "confirmed")
    return Seed(http, await sign_in(http, "ada"), project, open_cr, reusing)


async def test_the_list_filters_and_pages(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    got = await s.http.get(URL, params={"limit": 3}, headers=s.ada)
    assert got.status_code == 200, got.text
    first = got.json()
    assert first["total"] == 8
    assert [d["id"] for d in first["items"]] == ["D-0301", "D-0306", "D-0305"]
    rest = await s.http.get(
        URL, params={"limit": 3, "cursor": first["next_cursor"]}, headers=s.ada
    )
    assert [d["id"] for d in rest.json()["items"]] == ["D-0302", "D-0300", "D-0307"]
    row = next(d for d in rest.json()["items"] if d["id"] == "D-0300")
    assert row["reuses"] == 1
    assert row["project"] == {"id": s.project, "name": "Comp"}
    assert row["by"]["display_name"]
    assert first["items"][0]["project"] is None  # CR-0991 is from before INCEPTIQ
    statuses = {"status": ["superseded", "stated"]}
    picked = (await s.http.get(URL, params=statuses, headers=s.ada)).json()
    assert {d["id"] for d in picked["items"]} == {"D-0302", "D-0303"}
    mine = (
        await s.http.get(URL, params={"project_id": s.project}, headers=s.ada)
    ).json()
    assert {d["id"] for d in mine["items"]} == {"D-0300", "D-0302", "D-0303", "D-0304"}
    found = (await s.http.get(URL, params={"q": "crm.deal"}, headers=s.ada)).json()
    assert [d["id"] for d in found["items"]] == ["D-0305"]
    other = {"project_id": str(uuid.uuid4())}
    assert (await s.http.get(URL, params=other, headers=s.ada)).status_code == 404
    for bad in ({"cursor": "nope"}, {"status": "lost"}, {"q": "c"}):
        assert (await s.http.get(URL, params=bad, headers=s.ada)).status_code == 422


async def test_one_decision_names_its_holders_and_key(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    got = (await s.http.get(f"{URL}/D-0300", headers=s.ada)).json()
    assert got["decided_on"] == {
        "cr": s.open_cr,
        "question_id": f"Q-{s.open_cr[3:]}-01",
        "label": "D1",
    }
    assert [(r["cr"], r["label"], r["cr_status"]) for r in got["reused_by"]] == [
        (s.reusing_cr, "D1", "awaiting_answers")
    ]
    assert got["holders_open"] == sorted([s.open_cr, s.reusing_cr])
    assert [d["id"] for d in got["on_key"]] == [
        "D-0301",
        "D-0306",
        "D-0302",
        "D-0300",
        "D-0304",
        "D-0303",
    ]
    assert got["events"] == []
    assert (await s.http.get(f"{URL}/D-9999", headers=s.ada)).status_code == 404


async def test_retire_supersede_is_idempotent_with_one_event(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    body = {
        "reason": "Finance is rewriting the credit policy",
        "superseded_by": "D-0301",
    }
    with captured() as lines:
        done = await s.http.post(f"{URL}/D-0300/retire", json=body, headers=s.ada)
    assert done.status_code == 200, done.text
    got = done.json()
    assert (got["decision"]["status"], got["decision"]["superseded_by"]) == (
        "retired",
        "D-0301",
    )
    (event,) = got["events"]
    assert (event["type"], event["reason"], event["superseded_by"]) == (
        "retired",
        body["reason"],
        "D-0301",
    )
    assert event["by"] is not None
    assert got["holders_open"] == sorted([s.open_cr, s.reusing_cr])  # they keep it
    (line,) = [x for x in lines if x["event"] == "decision.retired"]
    assert line["attrs"] == {"superseded": True, "holders_open": 2}
    assert body["reason"] not in str(lines)  # never the reason
    again = await s.http.post(
        f"{URL}/D-0300/retire", json={"reason": "again"}, headers=s.ada
    )
    assert again.status_code == 200
    assert len(again.json()["events"]) == 1
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        assert KEY in await decisions.keys(session, org.id)  # D-0301 stays confirmed
        held = await decisions.get_decisions(session, ["D-0300"])
    assert held["D-0300"].status == "retired"
    plain = await s.http.post(
        f"{URL}/D-0304/retire", json={"reason": "old"}, headers=s.ada
    )
    assert plain.json()["decision"]["superseded_by"] is None


async def test_retire_refuses_what_it_cant_retire(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    cases: list[tuple[str, dict[str, str], int]] = [
        ("D-0303", {}, 409),  # superseded by an answer
        ("D-0302", {}, 409),  # stated
        ("D-0307", {}, 409),  # disputed: retiring it would put it back in force
        ("D-9999", {}, 404),
        ("D-0300", {"superseded_by": "D-0305"}, 422),  # another key
        ("D-0300", {"superseded_by": "D-0302"}, 422),  # not confirmed
        ("D-0300", {"superseded_by": "D-0304"}, 422),  # decided before it
        ("D-0300", {"superseded_by": "D-0306"}, 422),  # scopes don't overlap
        ("D-0300", {"superseded_by": "D-0300"}, 422),  # itself
        ("D-0300", {"superseded_by": "D-4040"}, 422),
    ]
    for did, extra, status in cases:
        got = await s.http.post(
            f"{URL}/{did}/retire", json={"reason": "why"} | extra, headers=s.ada
        )
        assert got.status_code == status, (did, extra, got.text)
    for did, words in (
        ("D-0303", "Already superseded"),
        ("D-0307", "Settle the dispute first: D-0307 is disputed"),
    ):
        got = await s.http.post(
            f"{URL}/{did}/retire", json={"reason": "x"}, headers=s.ada
        )
        assert str(got.json()["detail"]).startswith(words)
    for reason in ("", "   ", "x" * 501):
        got = await s.http.post(
            f"{URL}/D-0300/retire", json={"reason": reason}, headers=s.ada
        )
        assert got.status_code == 422
    unchanged = (await s.http.get(f"{URL}/D-0300", headers=s.ada)).json()
    assert (unchanged["decision"]["status"], unchanged["events"]) == ("confirmed", [])
