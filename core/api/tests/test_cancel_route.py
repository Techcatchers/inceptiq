"""Stop, edit and run again (ADR 0008 §6), against Postgres: who may, what each leaves
behind, Retry refusing a cancel, and the edit lock once approvals began."""

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.cr.bundle import as_person
from core.db.cr_rows import NewEvent, RunResult
from core.db.repos import crs, questions
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
NEW = "Pay 9% commission on closed deals. Credits come off first."


async def _made(http: AsyncClient, project: str, who: dict[str, str]) -> str:
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=who
    )
    return made.json()["id"]  # its LOGIQ run is open: no worker takes it here


async def test_stop_then_run_again_then_edit(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    ada = await sign_in(http, "ada")
    cr_id = await _made(http, project, sofia)
    stop, url = f"/api/crs/{cr_id}/cancel", f"/api/crs/{cr_id}"
    head = (await http.get(url, headers=sofia)).json()["run"]
    assert (head["state"], head["can_cancel"]) == ("running", True)
    assert head["started_at"] is not None
    assert (await http.post(stop, headers=lena)).status_code == 403
    stopped = await http.post(stop, headers=sofia)
    assert stopped.status_code == 200, stopped.text
    out = stopped.json()
    assert out["status"] == "on_hold"
    assert (out["run"]["state"], out["run"]["error_kind"]) == (
        "cancelled",
        "cancelled_by_user",
    )
    assert out["run"]["cancelled"]["by"]["display_name"] == "sofia"
    assert out["run"]["started_at"] is not None  # "after 0:58"
    assert (out["run"]["can_run_again"], out["run"]["can_edit"]) == (True, True)
    assert (await http.post(stop, headers=sofia)).status_code == 409  # nothing runs
    retry = await http.post(f"/api/crs/{cr_id}/retry", headers=sofia)
    assert retry.status_code == 409
    assert (await http.patch(url, json={"text": NEW}, headers=lena)).status_code == 403
    again = await http.patch(url, json={"text": TEXT}, headers=sofia)
    assert again.status_code == 202, again.text
    assert again.json()["status"] == "reopened"
    head = (await http.get(url, headers=sofia)).json()
    assert (head["run"]["state"], head["run"]["edited"]) == ("running", None)
    assert (await http.post(stop, headers=ada)).status_code == 200  # an admin may
    edited = await http.patch(url, json={"text": NEW}, headers=ada)
    assert edited.status_code == 202
    head = (await http.get(url, headers=sofia)).json()
    assert (head["text"], head["title"]) == (NEW, "Pay 9% commission on closed deals")
    assert head["run"]["edited"]["by"]["display_name"] == "ada"
    timeline = (await http.get(f"{url}/timeline", headers=sofia)).json()
    kinds = [e["type"] for e in timeline]
    assert kinds.count("run_cancelled") == 2
    assert kinds.count("edited") == 1
    conversation = (await http.get(f"{url}/conversation", headers=sofia)).json()
    assert {"run_cancelled", "edited"} <= {e["type"] for e in conversation}
    (edit,) = [e for e in conversation if e["type"] == "edited"]
    assert edit["text"] == TEXT  # the wording it replaced, kept in the ledger


async def test_once_approvals_begin_only_the_same_text_runs_again(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await _made(http, project, sofia)
    url = f"/api/crs/{cr_id}"
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        await crs.add_event(
            session,
            cr.org_id,
            cr_id,
            NewEvent(
                type="behaviour_approved",
                actor=as_person(cr.owner_id),
                data={"fingerprint": "0" * 64},
            ),
        )
        await session.commit()
    assert (await http.post(f"{url}/cancel", headers=sofia)).status_code == 200
    head = (await http.get(url, headers=sofia)).json()["run"]
    assert head["edit_locked_at"] is not None
    assert (head["can_edit"], head["can_run_again"]) == (False, True)
    locked = await http.patch(url, json={"text": NEW}, headers=sofia)
    assert locked.status_code == 409
    assert (
        await http.patch(url, json={"text": TEXT}, headers=sofia)
    ).status_code == 202


async def test_a_failed_run_is_edited_or_retried_never_run_again(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await _made(http, project, sofia)
    url = f"/api/crs/{cr_id}"
    assert (await http.patch(url, json={"text": NEW}, headers=sofia)).status_code == 409
    async with db() as session:
        run = await crs.latest_run(session, cr_id)
        assert run is not None
        await crs.finish_run(
            session, run.id, RunResult(outcome="error", error_kind="TimeoutError")
        )
        await session.commit()
    head = (await http.get(url, headers=sofia)).json()["run"]
    assert (head["state"], head["can_edit"], head["can_run_again"]) == (
        "failed",
        True,
        False,
    )
    assert (
        await http.patch(url, json={"text": TEXT}, headers=sofia)
    ).status_code == 409
    assert (await http.patch(url, json={"text": NEW}, headers=sofia)).status_code == 202


async def test_a_resting_cr_is_edited_only_while_waiting_on_clarification(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await _made(http, project, sofia)
    (asked,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    async with db() as session:
        run = await crs.latest_run(session, cr_id)
        assert run is not None
        await crs.finish_run(session, run.id, RunResult(outcome="ok"))
        await crs.update_cr(session, cr_id, status="in_business_review")
        await session.commit()
    url = f"/api/crs/{cr_id}"
    head = (await http.get(url, headers=sofia)).json()
    assert (head["run"]["state"], head["run"]["can_edit"]) == ("idle", False)
    for text in (NEW, TEXT):  # resting, not waiting on clarification
        refused = await http.patch(url, json={"text": text}, headers=sofia)
        assert refused.status_code == 409
    async with db() as session:
        await crs.update_cr(session, cr_id, status="awaiting_answers")
        await session.commit()
    head = (await http.get(url, headers=sofia)).json()
    assert head["run"]["can_edit"] is True  # waiting on answers
    assert (await http.post(f"{url}/cancel", headers=sofia)).status_code == 409
    same = await http.patch(url, json={"text": TEXT}, headers=sofia)
    assert same.status_code == 409  # the same text: reply instead
    assert (await http.patch(url, json={"text": NEW}, headers=sofia)).status_code == 202
    async with db() as session:
        gone = await questions.get_question(session, asked)
    assert gone is not None
    assert gone.status == "superseded"
