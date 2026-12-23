"""Azure DevOps through the API (ADR 0019 §1), against Postgres and the synthetic Azure
DevOps: the two routes on one row. An OAuth connect stores tokens with null
``details``; the credentials route stores the PAT and ``details``; switching either
way clears the other route's tokens or secrets; a refused PAT stores ``failed`` /
``auth_refused``. Core's own tests prove the token rules, isolation and no-leak."""

import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.testing import Sessions
from plugins.azure_devops.tests.fake import ORG, PAT, PROFILE, FakeAzureDevops

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
CALLBACK = "/api/integrations/azure_devops/callback"
COMP = f"{ORG}/Comp Planning/Comp Planning"


class Admin:
    def __init__(self, http: AsyncClient, ada: dict[str, str], pid: str) -> None:
        self.http, self.ada, self.pid = http, ada, pid

    async def paste(self, org: str = ORG, pat: str = PAT) -> Response:
        data = {
            "config": json.dumps({"organization": org}),
            "secrets": json.dumps({"pat": pat}),
        }
        return await self.http.post(
            f"/api/projects/{self.pid}/connections/azure_devops/credentials",
            data=data,
            headers=self.ada,
        )

    async def sign_in(self, code: str = "code-ada") -> Response:
        started = await self.http.post(
            f"/api/projects/{self.pid}/integrations/azure_devops/connect",
            headers=self.ada,
        )
        url = urlsplit(started.json()["redirect_url"])
        assert url.netloc == "login.microsoftonline.com"
        state = parse_qs(url.query)["state"][0]
        done = await self.http.get(
            CALLBACK, params={"state": state, "code": code}, headers=self.ada
        )
        assert done.status_code == 302
        assert "error" not in done.headers["location"], done.headers["location"]
        return done

    async def row(self) -> dict[str, Any]:
        listed = (
            await self.http.get(
                f"/api/projects/{self.pid}/connections", headers=self.ada
            )
        ).json()
        (row,) = listed
        return dict(row)

    async def refresh(self, cid: object) -> dict[str, Any]:
        path = f"/api/projects/{self.pid}/connections/{cid}/refresh"
        return dict((await self.http.post(path, headers=self.ada)).json())


async def admin(api: Api) -> Admin:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put(
        "/api/org", json={"slug": "kestrel", "name": "Kestrel Co"}, headers=ada
    )
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    return Admin(http, ada, str(made.json()["id"]))


async def stored(db: Sessions, cid: object) -> tuple[bool, dict[str, object]]:
    """Whether the row holds an access token, and its secrets' names and values."""
    async with db() as session:
        tokens = await connections.read_tokens(session, cid)  # type: ignore[arg-type]
        secrets = await connections.read_secrets(session, cid)  # type: ignore[arg-type]
    has_token = tokens is not None and tokens.access_token is not None
    return has_token, {k: v.get_secret_value() for k, v in secrets.items()}


async def test_a_pasted_pat_is_stored_with_details_and_reads_the_repos(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    saved = await a.paste(org=f"https://dev.azure.com/{ORG}/Comp%20Planning")
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert (body["health"], body["account"], body["tenant"]) == (
        "ok",
        "Ada Kestrel",
        ORG,
    )
    assert PAT not in saved.text
    assert body["credentials"]["config"] == {"organization": ORG}  # the bare name
    assert body["credentials"]["secrets_set"]["by"] == "ada"
    assert COMP in [r["ref"] for r in body["resources"]]
    assert await stored(db, body["id"]) == (False, {"pat": PAT})


@pytest.mark.parametrize(
    ("org", "pat", "status", "problem"),
    [
        (
            "no-such-org",
            PAT,
            422,
            {"reason": "invalid_field", "fields": ["organization"]},
        ),
        (ORG, "expired-pat", 422, {"reason": "auth_refused"}),
    ],
)
async def test_a_refused_form_stores_nothing(
    api: Api,
    ado: FakeAzureDevops,
    org: str,
    pat: str,
    status: int,
    problem: dict[str, object],
) -> None:
    a = await admin(api)
    refused = await a.paste(org=org, pat=pat)
    assert refused.status_code == status, refused.text
    body = refused.json()
    body["fields"] = [e["field"] for e in body.get("errors", [])] or None
    assert {k: body.get(k) for k in problem} == problem
    assert pat not in refused.text
    listed = await a.http.get(f"/api/projects/{a.pid}/connections", headers=a.ada)
    assert listed.json() == []


async def test_a_sign_in_stores_tokens_with_null_details(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    await a.sign_in()
    row = await a.row()
    assert (row["account"], row["credentials"]) == (PROFILE["emailAddress"], None)
    assert row["manage_url"] == "https://myapplications.microsoft.com/"
    body = await a.refresh(row["id"])
    assert body["health"] == "ok"
    assert "kestrel-labs/Labs/handbook" in [r["ref"] for r in body["resources"]]
    assert await stored(db, row["id"]) == (True, {})


async def test_switching_routes_clears_the_other_routes_secrets(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    await a.sign_in()
    cid = (await a.row())["id"]
    assert (await a.paste()).status_code == 200
    row = await a.row()
    assert (row["id"], row["credentials"] is not None) == (cid, True)
    assert await stored(db, cid) == (False, {"pat": PAT})  # the tokens went
    ado.codes.add("code-again")
    await a.sign_in("code-again")
    row = await a.row()
    assert (row["id"], row["credentials"]) == (cid, None)
    assert await stored(db, cid) == (True, {})  # the PAT went
    assert (await a.refresh(cid))["health"] == "ok"  # and it opens by tokens


async def test_a_refused_pat_stores_failed_auth_refused(
    api: Api, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    cid = (await a.paste()).json()["id"]
    ado.pats = {}  # expired or revoked
    body = await a.refresh(cid)
    assert (body["health"], body["credentials"]["health_code"]) == (
        "failed",
        "auth_refused",
    )


async def test_a_changed_org_with_a_blank_pat_never_reuses_the_stored_one(
    api: Api, db: Sessions, ado: FakeAzureDevops
) -> None:
    """The stored PAT was typed for one organization: another must be given its own."""
    a = await admin(api)
    cid = (await a.paste()).json()["id"]
    ado.pats["synthetic-pat-labs"] = {"kestrel-labs"}
    moved = await a.paste(org="kestrel-labs", pat="")
    assert moved.status_code == 422, moved.text
    body = moved.json()
    assert (body["reason"], [e["field"] for e in body["errors"]]) == (
        "invalid_field",
        ["pat"],
    )
    labs = [r for r in ado.requests if r.url.path.startswith("/kestrel-labs/")]
    assert labs == []  # the stored PAT never went to the other org
    assert await stored(db, cid) == (False, {"pat": PAT})  # nothing stored
    kept = await a.paste(pat="")  # same org: a blank PAT keeps the stored one
    assert kept.status_code == 200, kept.text


async def test_every_role_sees_which_route_a_row_used(
    api: Api, ado: FakeAzureDevops
) -> None:
    a = await admin(api)
    val = await bearer(a.http, "val")
    await a.paste()
    for user in (a.ada, val):
        listed = await a.http.get(f"/api/projects/{a.pid}/connections", headers=user)
        assert [row["via"] for row in listed.json()] == ["credentials"]
    await a.sign_in()
    for user in (a.ada, val):
        listed = await a.http.get(f"/api/projects/{a.pid}/connections", headers=user)
        assert [row["via"] for row in listed.json()] == ["sign_in"]


async def test_without_the_app_only_the_token_route_connects(
    api: Api, db: Sessions, ado: FakeAzureDevops, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deployment with no Entra app (neither key set) boots, lists the plugin
    without sign-in, refuses a sign-in start, and connects by a pasted PAT."""
    monkeypatch.delenv("IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID")
    monkeypatch.delenv("IQ_PLUGIN_AZURE_DEVOPS_CLIENT_SECRET")
    a = await admin(api)
    listed = {
        i["manifest"]["id"]: i
        for i in (await a.http.get("/api/integrations", headers=a.ada)).json()
    }
    assert (listed["azure_devops"]["enabled"], listed["azure_devops"]["sign_in"]) == (
        True,
        False,
    )
    started = await a.http.post(
        f"/api/projects/{a.pid}/integrations/azure_devops/connect", headers=a.ada
    )
    assert started.status_code == 409
    saved = await a.paste()
    assert saved.status_code == 200, saved.text
    assert saved.json()["health"] == "ok"
    assert await stored(db, saved.json()["id"]) == (False, {"pat": PAT})
