"""Jira through the API (ADR 0011 §1, §4, §5): the generic connect flow, a rotated refresh
token stored, the scope's intake rule checked on save, and the composer's paste
(``tickets.resolve``). Postgres and the synthetic Atlassian."""

import uuid
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.repos import tickets as tickets_repo
from core.db.rows import NewTokens, Project
from core.db.testing import Sessions
from core.integrations import Registry, tickets
from core.integrations.tests.tickets import LENA, issue
from plugins.jira.tests.conftest import ENV
from plugins.jira.tests.fake import ADMIN, CLIENT_SECRET, CLOUD, SITE_URL, FakeJira

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = {"slug": "kestrel", "name": "Kestrel Co"}
REQ, DISP = f"{CLOUD}/REQ", f"{CLOUD}/DISP"


async def connected(api: Api) -> tuple[AsyncClient, dict[str, str], str, str]:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    created = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    pid = str(created.json()["id"])
    started = await http.post(
        f"/api/projects/{pid}/integrations/jira/connect", headers=ada
    )
    state = parse_qs(urlsplit(str(started.json()["redirect_url"])).query)["state"][0]
    done = await http.get(
        "/api/integrations/jira/callback",
        params={"state": state, "code": "code-ada"},
        headers=ada,
    )
    assert "error" not in done.headers["location"]
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    cid = str(row["id"])
    await http.post(f"/api/projects/{pid}/connections/{cid}/refresh", headers=ada)
    return http, ada, pid, cid


async def expire(db: Sessions, connection_id: str) -> str:
    """Expire the stored access token; returns the stored refresh token."""
    async with db() as session:
        stored = await connections.read_tokens(session, uuid.UUID(connection_id))
        assert stored is not None
        assert stored.access_token is not None
        assert stored.refresh_token is not None
        fresh = NewTokens(
            access_token=stored.access_token,
            expires_at=datetime.now(UTC),
            refresh_token=None,
            refresh_expires_at=None,
        )
        await connections.store_tokens(session, uuid.UUID(connection_id), fresh)
        await session.commit()
        return stored.refresh_token.get_secret_value()


async def test_connect_then_a_refresh_stores_the_rotated_token(
    api: Api, db: Sessions, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert (row["account"], row["health"], row["tenant"]) == (
        "Ada Admin",
        "ok",
        SITE_URL,
    )
    assert [r["ref"] for r in row["resources"]] == [REQ, DISP]
    spent = await expire(db, cid)
    jira.refreshed_with.clear()
    body = (
        await http.post(f"/api/projects/{pid}/connections/{cid}/refresh", headers=ada)
    ).json()
    assert body["health"] == "ok"
    assert jira.refreshed_with == [spent]
    rotated = await expire(db, cid)
    assert rotated != spent  # the new refresh token was stored
    await http.post(f"/api/projects/{pid}/connections/{cid}/refresh", headers=ada)
    assert jira.refreshed_with == [spent, rotated]  # the old one never again
    text = str(body) + str(row)
    for secret in (*jira.access_tokens, *jira.refresh_tokens, CLIENT_SECRET):
        assert secret not in text
    assert ADMIN["emailAddress"] not in text


async def test_the_intake_rule_is_checked_on_save_and_its_since_kept(
    api: Api, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    url = f"/api/projects/{pid}/connections/{cid}"
    every = await http.put(
        url, json={"scope": {"all": True}, "enabled": True}, headers=ada
    )
    assert every.status_code == 422  # a tickets scope lists its projects
    jira.refuse_jql = "Field 'labls' does not exist or you do not have permission."
    rule = {"resources": [REQ], "intake": {"filter": "labls = intake"}}
    refused = await http.put(url, json={"scope": rule, "enabled": True}, headers=ada)
    problem = refused.json()
    assert (refused.status_code, problem["type"], problem["detail"]) == (
        422,
        "filter_refused",
        "Field 'labls' does not exist or you do not have permission.",  # as is
    )
    jira.refuse_jql = None
    rule["intake"] = {"filter": "labels = intake", "since": "2020-01-01T00:00:00Z"}
    saved = await http.put(url, json={"scope": rule, "enabled": True}, headers=ada)
    intake = saved.json()["scope"]["intake"]
    assert (saved.status_code, intake["matches"]) == (200, 4)
    assert not intake["since"].startswith("2020")  # the server's, not the client's
    again = await http.put(url, json={"scope": rule, "enabled": True}, headers=ada)
    assert again.json()["scope"]["intake"]["since"] == intake["since"]
    assert saved.json()["sync"]["resources"][REQ]["status"] == "queued"


async def test_a_pasted_key_or_url_resolves_and_one_out_of_scope_is_refused(
    api: Api, db: Sessions, jira: FakeJira, monkeypatch: pytest.MonkeyPatch
) -> None:
    http, ada, pid, cid = await connected(api)
    scope = {"scope": {"resources": [REQ]}, "enabled": True}
    await http.put(f"/api/projects/{pid}/connections/{cid}", json=scope, headers=ada)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(tickets, "session_scope", db)  # the test's transaction
    registry = Registry.load(["jira"], ENV)
    project = Project(id=uuid.UUID(pid), slug="comp", name="Comp")
    found = await tickets.resolve(registry, project, "REQ-1")
    assert found is not None
    assert (found.kind, found.ref.system, found.ref.key) == ("opened", "jira", "REQ-1")
    assert found.ref.url == f"{SITE_URL}/browse/REQ-1"
    assert found.text.startswith("CR-1042: Pay 8% commission")
    assert found.reporter is not None
    assert found.reporter.name == "Sofia Lindqvist"
    pasted = f" {SITE_URL}/browse/REQ-1 "
    assert await tickets.resolve(registry, project, pasted) == found
    assert await tickets.resolve(registry, project, "Pay 8%") is None
    with pytest.raises(
        tickets.OutOfScopeError, match="DISP-1 isn't in the project's Jira scope"
    ):
        await tickets.resolve(registry, project, "DISP-1")
    await registry.aclose()


async def test_check_filter_answers_without_saving_and_only_admins_change_it(
    api: Api, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    url = f"/api/projects/{pid}/connections/{cid}"
    rule = {"resources": [REQ], "intake": {"filter": "labels = intake"}}
    checked = await http.put(
        url, json={"scope": rule, "enabled": True, "dry_run": True}, headers=ada
    )
    intake = checked.json()["scope"]["intake"]
    assert (checked.status_code, intake["matches"], intake["saved_by"]) == (
        200,
        4,
        "ada",
    )
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert (row["scope"]["intake"], row["enabled"]) == (None, False)  # nothing stored
    held = await http.get(f"{url}/held", headers=await bearer(http, "val"))
    assert (held.status_code, held.json()) == (
        200,
        [],
    )  # anyone in the project reads it
    missing = await http.get(
        f"/api/projects/{pid}/connections/{uuid.uuid4()}/held", headers=ada
    )
    assert missing.status_code == 404
    jira.refuse_jql = "Field 'labls' does not exist."
    refused = await http.put(
        url, json={"scope": rule, "enabled": True, "dry_run": True}, headers=ada
    )
    assert (refused.status_code, refused.json()["type"]) == (422, "filter_refused")
    assert refused.json()["detail"] == "Field 'labls' does not exist."
    eli = await bearer(http, "eli")  # an editor
    edited = await http.put(url, json={"scope": rule, "enabled": True}, headers=eli)
    assert edited.status_code == 403
    (person, *_) = (await http.get("/api/people", headers=ada)).json()
    mapped = await http.patch(  # "This is…" writes identities: admins only
        f"/api/people/{person['id']}",
        json={"identities": {"jira": "712020:x"}},
        headers=eli,
    )
    assert mapped.status_code == 403


async def test_held_issues_name_the_reporter_and_admins_see_the_account(
    api: Api, db: Sessions, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    url = f"/api/projects/{pid}/connections/{cid}"
    await http.put(
        url, json={"scope": {"resources": [REQ]}, "enabled": True}, headers=ada
    )
    since = "2026-11-15T09:30:00+00:00"
    held: list[JsonValue] = [
        {"key": "REQ-1", "reason": "unmapped_reporter", "held_since": since}
    ]
    async with db() as session:
        row = await connections.get_connection(session, uuid.UUID(pid), uuid.UUID(cid))
        assert row is not None
        await tickets_repo.load(
            session,
            org_id=row.org_id,
            project_id=row.project_id,
            connection_id=row.id,
            system="jira",
            object_=REQ,
            nodes=[issue("REQ-1", reporter=LENA)],
            observed_at=datetime.now(UTC),
            full=False,
        )
        await connections.set_sync(session, row.project_id, row.id, REQ, {"held": held})
        await session.commit()
    (mine,) = (await http.get(f"{url}/held", headers=ada)).json()
    assert (mine["key"], mine["reporter_name"], mine["reporter_account"]) == (
        "REQ-1",
        "Lena Brandt",
        "acc-lena",
    )
    assert mine["held_since"].startswith("2026-11-15T09:30")
    (theirs,) = (
        await http.get(f"{url}/held", headers=await bearer(http, "eli"))
    ).json()
    assert (theirs["reporter_name"], theirs["reporter_account"]) == (
        "Lena Brandt",
        None,
    )


async def test_non_admins_see_the_in_scope_projects_names_only(
    api: Api, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    url = f"/api/projects/{pid}/connections/{cid}"
    await http.put(
        url, json={"scope": {"resources": [REQ]}, "enabled": True}, headers=ada
    )
    listed = f"/api/projects/{pid}/connections"
    (theirs,) = (await http.get(listed, headers=await bearer(http, "val"))).json()
    assert theirs["resources"] == [
        {
            "ref": REQ,  # already in scope.resources, which everyone reads
            "name": "kestrel-sandbox / Change Requests",
            "attrs": {
                "site_name": "kestrel-sandbox",
                "site_url": SITE_URL,
                "project_name": "Change Requests",
            },
        }
    ]
    (mine,) = (await http.get(listed, headers=ada)).json()
    assert [r["ref"] for r in mine["resources"]] == [REQ, DISP]  # the whole grant
