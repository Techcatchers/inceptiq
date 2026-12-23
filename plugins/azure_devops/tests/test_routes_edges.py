"""QA edges for ADR 0019 through the API, against Postgres and the
synthetic Azure DevOps: no PAT, token, ref, org or project in a log line or an API
answer; an OAuth row never opens with secrets, even stale ones left on it; a PAT row
never opens with tokens; a revoked PAT is ``failed`` / ``auth_refused`` and a new paste
heals it."""

import json

import pytest
from sqlalchemy import text

from core.api.tests.conftest import Api, bearer
from core.db.testing import Sessions
from core.logging import captured
from plugins.azure_devops.tests.fake import ORG, PAT, FakeAzureDevops, basic
from plugins.azure_devops.tests.test_routes import admin, stored

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
PROJECT = "Comp Planning"
NEW_PAT = "synthetic-pat-0019-renewed"  # gitleaks:allow (synthetic test value)


def secrets_of(ado: FakeAzureDevops) -> list[str]:
    return [
        PAT,
        basic(PAT).removeprefix("Basic "),
        *ado.access_tokens,
        *ado.refresh_tokens,
    ]


async def test_the_pat_route_logs_and_answers_no_secret_or_name(
    api: Api, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    with captured() as lines:
        saved = await a.paste()
        cid = saved.json()["id"]
        healthy = await a.refresh(cid)
        ado.pats = {}  # revoked
        refused = await a.refresh(cid)
        listed = await a.http.get(f"/api/projects/{a.pid}/connections", headers=a.ada)
    answers = saved.text + json.dumps([healthy, refused]) + listed.text
    said = json.dumps(lines, default=str)
    for secret in secrets_of(ado):
        assert secret not in answers
        assert secret not in said
    for name in (ORG, PROJECT):  # ADR 0019 rule 6: never an org, project or ref
        assert name not in said, [
            x for x in lines if name in json.dumps(x, default=str)
        ]


async def test_the_sign_in_logs_and_answers_no_token_or_name(
    api: Api, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    with captured() as lines:
        done = await a.sign_in()
        row = await a.row()
        body = await a.refresh(row["id"])
    answers = done.headers["location"] + json.dumps([row, body])
    said = json.dumps(lines, default=str)
    assert "code-ada" not in said
    for secret in secrets_of(ado):
        assert secret not in answers
        assert secret not in said
    for name in (ORG, PROJECT, "kestrel-labs"):
        assert name not in said, [
            x for x in lines if name in json.dumps(x, default=str)
        ]


async def test_an_oauth_row_with_stale_secrets_still_opens_by_its_tokens(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    await a.sign_in()
    cid = (await a.row())["id"]
    async with db() as session:  # a stray PAT on an OAuth row: details stays null
        await session.execute(
            text("UPDATE connection SET secrets = :s WHERE id = :id"),
            {"s": json.dumps({"pat": PAT}), "id": cid},
        )
        await session.commit()
    ado.requests.clear()
    body = await a.refresh(cid)
    assert body["health"] == "ok"
    sent = {r.headers.get("authorization", "") for r in ado.requests}
    assert sent
    assert all(h.startswith("Bearer ") for h in sent)
    assert basic(PAT) not in sent


async def test_a_pat_row_with_stale_tokens_opens_by_its_pat(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    cid = (await a.paste()).json()["id"]
    token = str(ado.issue()["access_token"])
    async with db() as session:  # a stray token on a PAT row
        await session.execute(
            text("UPDATE connection SET access_token = :t WHERE id = :id"),
            {"t": token, "id": cid},
        )
        await session.commit()
    ado.requests.clear()
    assert (await a.refresh(cid))["health"] == "ok"
    assert {r.headers.get("authorization") for r in ado.requests} == {basic(PAT)}


async def test_a_new_paste_heals_a_revoked_pat_on_the_same_row(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    cid = (await a.paste()).json()["id"]
    ado.pats = {}
    assert (await a.refresh(cid))["health"] == "failed"
    ado.pats = {NEW_PAT: {ORG}}
    healed = await a.paste(pat=NEW_PAT)
    assert healed.status_code == 200, healed.text
    assert (healed.json()["id"], healed.json()["health"]) == (cid, "ok")
    assert await stored(db, cid) == (False, {"pat": NEW_PAT})
    assert (await a.refresh(cid))["health"] == "ok"  # the cached connection reopened


async def test_a_viewer_sees_no_credentials_on_a_pat_row(
    api: Api, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    await a.paste()
    val = await bearer(a.http, "val")
    listed = await a.http.get(f"/api/projects/{a.pid}/connections", headers=val)
    assert listed.status_code == 200, listed.text
    for row in listed.json():
        assert row["credentials"] is None
    assert PAT not in listed.text
