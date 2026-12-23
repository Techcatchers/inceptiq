"""QA's retire cases (ADR 0017 §5) on test_kb_decisions_api's seed, against Postgres:
after a retire, routing over the stored key asks again and never falls back to an older
confirmed decision; after a supersede it reuses the replacement; a CR holding the
retired decision keeps its fingerprint; the Retired filter and the project filter list
it; and a supersede to an expired replacement is refused."""

from datetime import UTC, datetime, timedelta

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_kb_decisions_api import KEY, URL, Seed, seed
from core.cr import asking, bundle
from core.cr.loop import current_fingerprint
from core.db.repos import crs, decisions, profile
from core.db.testing import Sessions
from core.db.tests.kb_seed import expire
from core.risk import routing

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _route(db: Sessions, scope: dict[str, str]) -> tuple[str, str | None]:
    """What a new question on ``KEY`` gets, from the stored decisions."""
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        known = asking._known(await decisions.by_key(s, org.id, KEY))  # pyright: ignore[reportPrivateUsage]
    verdict, match = routing.reuse(KEY, scope, known, datetime.now(UTC))
    return verdict, match.id if match else None


async def _fingerprint(db: Sessions, cr_id: str) -> str:
    async with db() as s:
        cr = await crs.get_cr(s, cr_id)
        assert cr is not None
        return current_fingerprint(await bundle.load(s, cr))


async def _retire(s: Seed, did: str, **extra: str) -> dict[str, object]:
    body = {"reason": "Finance rewrote the policy"} | extra
    got = await s.http.post(f"{URL}/{did}/retire", json=body, headers=s.ada)
    assert got.status_code == 200, got.text
    return got.json()


async def test_a_new_question_is_asked_again_never_given_an_older_one(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    assert await _route(db, {}) == ("reused", "D-0301")  # the newest confirmed
    await _retire(s, "D-0301")
    # D-0304 (older, confirmed, the same scope) must not quietly take its place
    assert await _route(db, {}) == ("asked_again", "D-0301")
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        assert KEY in await decisions.keys(session, org.id)  # D-0300 and D-0304 hold it


async def test_a_supersede_reuses_the_replacement(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    await _retire(s, "D-0300", superseded_by="D-0301")
    assert await _route(db, {"region": "EU"}) == ("reused", "D-0301")


async def test_a_holder_keeps_its_fingerprint_and_the_filters_list_it(
    api: Api, db: Sessions
) -> None:
    s = await seed(api, db)
    before = await _fingerprint(db, s.open_cr)
    reused_before = await _fingerprint(db, s.reusing_cr)
    await _retire(s, "D-0300")
    assert await _fingerprint(db, s.open_cr) == before
    assert await _fingerprint(db, s.reusing_cr) == reused_before
    retired = await s.http.get(URL, params={"status": "retired"}, headers=s.ada)
    assert [d["id"] for d in retired.json()["items"]] == ["D-0300"]
    mine = {"status": "retired", "project_id": s.project}
    got = await s.http.get(URL, params=mine, headers=s.ada)
    assert got.json()["total"] == 1
    events = (await s.http.get(f"{URL}/D-0300", headers=s.ada)).json()["events"]
    assert [(e["type"], e["by"]["display_name"] is not None) for e in events] == [
        ("retired", True)
    ]


async def test_supersede_by_an_expired_replacement(api: Api, db: Sessions) -> None:
    """A replacement already past its ``valid_until`` can't be reused, so a supersede
    to it is refused, and nothing changes."""
    s = await seed(api, db)
    async with db() as session:
        past = datetime.now(UTC) - timedelta(days=1)
        await expire(session, "D-0301", past)
        await session.commit()
    got = await s.http.post(
        f"{URL}/D-0300/retire",
        json={"reason": "x", "superseded_by": "D-0301"},
        headers=s.ada,
    )
    assert got.status_code == 422, got.text  # an expired one is never reused
    assert got.json()["detail"] == "D-0301 has expired"
    unchanged = (await s.http.get(f"{URL}/D-0300", headers=s.ada)).json()
    assert (unchanged["decision"]["status"], unchanged["events"]) == ("confirmed", [])
    assert unchanged["decision"]["superseded_by"] is None
