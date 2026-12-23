"""Archive and unarchive, against Postgres: the requester only, a
running stage stopped first, the 409s, the lists, the inbox, and answers and replies
refused while archived."""

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.db.cr_rows import RunResult
from core.db.repos import crs
from core.db.testing import Sessions
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _made(http: AsyncClient, project: str, who: dict[str, str]) -> str:
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=who
    )
    return made.json()["id"]  # its LOGIQ run is open: no worker takes it here


async def _ids(
    http: AsyncClient, project: str, scope: str, who: dict[str, str]
) -> list[str]:
    url = f"/api/projects/{project}/crs"
    listed = await http.get(url, params={"scope": scope}, headers=who)
    assert listed.status_code == 200, listed.text
    return [c["id"] for c in listed.json()["rows"]]


async def test_the_requester_archives_a_running_cr_and_brings_it_back(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    ada = await sign_in(http, "ada")
    cr_id = await _made(http, project, sofia)
    url = f"/api/crs/{cr_id}"
    head = (await http.get(url, headers=sofia)).json()
    assert (head["can_archive"], head["can_unarchive"], head["archived"]) == (
        True,
        False,
        None,
    )
    assert not (await http.get(url, headers=ada)).json()["can_archive"]  # an admin
    for who in (lena, ada):  # app roles never count
        assert (await http.post(f"{url}/archive", headers=who)).status_code == 403
    with captured() as lines:
        archived = await http.post(f"{url}/archive", headers=sofia)
    assert archived.status_code == 200, archived.text
    assert ("cr.archived", cr_id) in {
        (line["event"], line.get("cr_id")) for line in lines
    }
    out = archived.json()
    assert out["status"] == "on_hold"  # the running stage was stopped first
    assert (out["run"]["state"], out["run"]["error_kind"]) == (
        "cancelled",
        "cancelled_by_user",
    )
    assert out["archived"]["by"]["display_name"] == "sofia"
    assert (out["can_archive"], out["can_unarchive"]) == (False, True)
    run = out["run"]
    assert (run["can_run_again"], run["can_edit"], run["can_cancel"]) == (
        False,
        False,
        False,
    )
    assert (await http.post(f"{url}/archive", headers=sofia)).status_code == 409
    replied = await http.post(f"{url}/messages", json={"text": "Hi"}, headers=sofia)
    assert replied.status_code == 409
    assert (await http.post(f"{url}/retry", headers=sofia)).status_code == 409
    rerun = await http.patch(url, json={"text": TEXT}, headers=sofia)
    assert rerun.status_code == 409
    assert (
        await _ids(http, project, "mine", sofia),
        await _ids(http, project, "all", sofia),
    ) == ([], [])
    assert await _ids(http, project, "archived", sofia) == [cr_id]
    timeline = (await http.get(f"{url}/timeline", headers=sofia)).json()
    shown = [(e["type"], e["reason"]) for e in timeline]
    assert ("archived", "Archived by sofia") in shown
    assert ("run_cancelled", "Cancelled by sofia") in shown
    for who in (lena, ada):
        assert (await http.post(f"{url}/unarchive", headers=who)).status_code == 403
    with captured() as lines:
        back = await http.post(f"{url}/unarchive", headers=sofia)
    assert back.status_code == 200, back.text
    assert "cr.unarchived" in {line["event"] for line in lines}
    out = back.json()
    assert (out["archived"], out["can_archive"], out["can_unarchive"]) == (
        None,
        True,
        False,
    )
    assert out["status"] == "on_hold"  # nothing re-runs by itself
    assert (out["run"]["state"], out["run"]["can_run_again"]) == ("cancelled", True)
    async with db() as session:
        latest = await crs.latest_run(session, cr_id)
    assert latest is not None
    assert latest.ended_at is not None
    assert (await http.post(f"{url}/unarchive", headers=sofia)).status_code == 409
    timeline = (await http.get(f"{url}/timeline", headers=sofia)).json()
    assert ("unarchived", "Unarchived by sofia") in [
        (e["type"], e["reason"]) for e in timeline
    ]
    assert await _ids(http, project, "mine", sofia) == [cr_id]
    assert await _ids(http, project, "archived", sofia) == []


async def test_a_finalized_cr_cant_be_archived(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await _made(http, project, sofia)
    async with db() as session:
        await crs.update_cr(session, cr_id, status="approved_for_dev")
        await session.commit()
    url = f"/api/crs/{cr_id}"
    assert not (await http.get(url, headers=sofia)).json()["can_archive"]
    assert (await http.post(f"{url}/archive", headers=sofia)).status_code == 409
    assert (await http.post(f"{url}/unarchive", headers=sofia)).status_code == 409


async def test_an_archived_cr_leaves_the_inbox_and_the_lists_of_those_involved(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    cr_id = await _made(http, project, sofia)
    (qid,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    async with db() as session:
        run = await crs.latest_run(session, cr_id)
        assert run is not None
        await crs.finish_run(session, run.id, RunResult(outcome="ok"))
        await session.commit()
    inbox = (await http.get("/api/inbox", headers=lena)).json()
    assert [i["question"]["id"] for i in inbox] == [qid]
    assert await _ids(http, project, "involved", lena) == [cr_id]
    url = f"/api/crs/{cr_id}"
    archived = await http.post(f"{url}/archive", headers=sofia)
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "awaiting_answers"  # nothing was running
    assert (await http.get("/api/inbox", headers=lena)).json() == []
    assert await _ids(http, project, "involved", lena) == []
    assert await _ids(http, project, "completed", lena) == []
    theirs = await http.get(
        f"/api/projects/{project}/crs", params={"scope": "archived"}, headers=lena
    )
    (row,) = theirs.json()["rows"]
    assert (row["id"], row["raised_by"]["display_name"]) == (cr_id, "sofia")
    assert [d["name"] for d in row["departments"]] == ["Finance"]
    answer = {"option_id": "close"}
    refused = await http.post(
        f"/api/questions/{qid}/answers", json=answer, headers=lena
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == "This request is archived"
    assert (await http.post(f"{url}/unarchive", headers=sofia)).status_code == 200
    inbox = (await http.get("/api/inbox", headers=lena)).json()
    assert [i["question"]["id"] for i in inbox] == [qid]
    assert await _ids(http, project, "archived", lena) == []
    answered = await http.post(
        f"/api/questions/{qid}/answers", json=answer, headers=lena
    )
    assert answered.status_code == 200, answered.text


async def test_nothing_changes_or_builds_while_archived(api: Api, db: Sessions) -> None:
    """Approve, Keep, Try your own, Remove, Reroute, a reply, Retry, Edit and Run
    PROTOLAB again are 409 while archived, before anything is read or written; each
    is the requester's or any editor's otherwise."""
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    cr_id = await _made(http, project, sofia)
    url = f"/api/crs/{cr_id}"
    assert (await http.post(f"{url}/archive", headers=sofia)).status_code == 200
    record = {"amount_cents": 5_000_000, "credits_cents": 1_000_000}
    keep = {
        "record": record,
        "kind": "normal",
        "title": "Big deal",
        "simulation_id": "S",
    }
    writes = [
        ("POST", f"{url}/behaviour/approval", {"fingerprint": "0" * 64}, sofia),
        ("POST", f"{url}/simulation/records", keep, lena),
        ("POST", f"{url}/simulation/try", {"record": record}, lena),
        ("DELETE", f"{url}/simulation/records/kept:{cr_id}:x", None, lena),
        ("POST", f"{url}/reroute", None, sofia),
        ("POST", f"{url}/messages", {"text": "Hi"}, sofia),
        ("POST", f"{url}/retry", None, sofia),
        ("PATCH", url, {"text": TEXT}, sofia),
        ("POST", f"{url}/simulation", None, sofia),
    ]
    for method, path, body, who in writes:
        got = await http.request(method, path, json=body, headers=who)
        assert (got.status_code, got.json()["detail"]) == (
            409,
            "This request is archived",
        ), path
    async with db() as session:
        events = await crs.list_events(session, cr_id)
    assert not {"behaviour_approved", "record_kept", "record_removed"} & {
        e.type for e in events
    }
