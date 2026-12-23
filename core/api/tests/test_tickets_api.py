"""``GET …/projects/{id}/tickets`` (ADR 0011 §5; ADR 0004 §10 row 13, amended 26 Nov
2026): the composer's Attach picker. The project's synced tickets that aren't a
request yet, newest change first, with the text a CR made from one would hold; the
three states the web words; and editors and admins only.

``acme`` stands in for a ticket system, as it does in ``test_cr_tickets``.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections, crs, profile
from core.db.repos import tickets as repo
from core.db.rows import HealthCheck, IntegrationScope, NewConnection
from core.db.testing import Sessions
from core.integrations import service
from core.integrations.registry import Registry
from core.integrations.tests.tickets import LENA, SAM, issue
from inceptiq_sdk import Resource

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG: dict[str, object] = {"slug": "kestrel", "name": "Kestrel Co"}
SYSTEM = "acme"
REF = "site-1/REQ"
READ_AT = datetime(2026, 11, 26, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
def tickets_category(monkeypatch: pytest.MonkeyPatch) -> None:
    """``acme`` is a tickets plugin; nothing else is."""

    def category(registry: Registry, plugin_id: str) -> str | None:
        del registry
        return "tickets" if plugin_id == SYSTEM else None

    monkeypatch.setattr(service, "category", category)


async def project_of(http: AsyncClient, admin: dict[str, str], name: str) -> str:
    await http.put("/api/org", json=ORG, headers=admin)
    made = await http.post("/api/projects", json={"name": name}, headers=admin)
    return str(made.json()["id"])


async def connect(db: Sessions, project_id: str, *, plugin_id: str = SYSTEM) -> str:
    """A connection with ``REF`` in scope, named by the grant."""
    async with db() as s:
        row = await connections.upsert_connection(
            s,
            project_id=uuid.UUID(project_id),
            plugin_id=plugin_id,
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u",
                account="a",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
            ),
            created_by="ada",
        )
        await connections.record_health(
            s,
            row.project_id,
            row.id,
            HealthCheck(
                health="ok",
                detail="",
                checked_at=READ_AT,
                resources=[Resource(ref=REF, name="Requests")],
            ),
        )
        await connections.put_scope(
            s,
            row.project_id,
            row.id,
            scope=IntegrationScope(resources=[REF]),
            enabled=True,
        )
        await s.commit()
        return str(row.id)


async def sync(
    db: Sessions, project_id: str, connection_id: str, keys: list[str]
) -> None:
    """Store ``keys`` as the project's synced issues, one minute apart."""
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        await repo.load(
            s,
            org_id=org.id,
            project_id=uuid.UUID(project_id),
            connection_id=uuid.UUID(connection_id),
            system=SYSTEM,
            object_=REF,
            nodes=[
                issue(
                    key,
                    summary=f"Summary of {key}",
                    text=f"Description of {key}.",
                    minute=n,
                    reporter=SAM if n else LENA,
                )
                for n, key in enumerate(keys)
            ],
            observed_at=READ_AT,
            full=True,
        )
        await s.commit()


async def made_from(db: Sessions, project_id: str, key: str) -> None:
    """A CR already made from ticket ``key``, as the intake would."""
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        person = await profile.ensure_person(
            s, login="ada", app_role="admin", seen=False
        )
        assert person is not None
        await crs.create_cr(
            s,
            org_id=org.id,
            project_id=uuid.UUID(project_id),
            owner_id=person.id,
            title=key,
            text="Pay 8% on closed deals",
            status="draft",
            idempotency_key=None,
            external=(SYSTEM, key, f"https://tracker.example/{key}"),
        )
        await s.commit()


async def test_waiting_tickets_fill_the_composer_newest_first(
    api: Api, db: Sessions
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    cid = await connect(db, pid)
    await sync(db, pid, cid, ["REQ-9", "REQ-2", "REQ-3"])
    await made_from(db, pid, "REQ-2")  # already a request: never offered again
    body = (await http.get(f"/api/projects/{pid}/tickets", headers=ada)).json()
    assert (body["state"], body["waiting"], body["limit"]) == ("ready", 2, 100)
    # REQ-9 is the oldest change and the highest key: the order is the change.
    assert [t["key"] for t in body["tickets"]] == ["REQ-3", "REQ-9"]
    assert body["sources"] == [
        {
            "connection_id": cid,
            "system": SYSTEM,
            "enabled": True,
            "health": "ok",
        }
    ]
    newest = body["tickets"][0]
    assert newest["summary"] == "Summary of REQ-3"
    assert newest["request"] == "Summary of REQ-3\n\nDescription of REQ-3."
    assert (newest["resource"], newest["resource_name"]) == (REF, "Requests")
    assert (newest["reporter"], newest["url"]) == (
        SAM.name,
        "https://tracker.example/REQ-3",
    )
    assert newest["synced_at"].startswith("2026-11-26T09:00:00")
    assert newest["updated"].startswith("2026-11-15T09:02:00")


async def test_the_three_states_are_told_apart(api: Api, db: Sessions) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    bare = (await http.get(f"/api/projects/{pid}/tickets", headers=ada)).json()
    assert (bare["state"], bare["sources"], bare["tickets"]) == (
        "not_connected",
        [],
        [],
    )
    other = await http.post("/api/projects", json={"name": "Other"}, headers=ada)
    await connect(db, str(other.json()["id"]), plugin_id="codehost")  # not tickets
    not_tickets = (
        await http.get(f"/api/projects/{other.json()['id']}/tickets", headers=ada)
    ).json()
    assert not_tickets["state"] == "not_connected"
    cid = await connect(db, pid)
    empty = (await http.get(f"/api/projects/{pid}/tickets", headers=ada)).json()
    assert (empty["state"], empty["waiting"], empty["tickets"]) == (
        "none_waiting",
        0,
        [],
    )
    assert [s["system"] for s in empty["sources"]] == [SYSTEM]  # the web names it
    await sync(db, pid, cid, ["REQ-1"])
    await made_from(db, pid, "REQ-1")  # synced, but every one is a request already
    taken = (await http.get(f"/api/projects/{pid}/tickets", headers=ada)).json()
    assert (taken["state"], taken["waiting"]) == ("none_waiting", 0)


async def test_only_editors_and_admins_read_it(api: Api, db: Sessions) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    cid = await connect(db, pid)
    await sync(db, pid, cid, ["REQ-1"])
    path = f"/api/projects/{pid}/tickets"
    editor = await http.get(path, headers=await bearer(http, "eli"))
    assert [t["key"] for t in editor.json()["tickets"]] == ["REQ-1"]
    viewer = await http.get(path, headers=await bearer(http, "val"))
    assert viewer.status_code == 403
    assert (
        await http.get(f"/api/projects/{cid}/tickets", headers=ada)
    ).status_code == 404


async def attach(
    http: AsyncClient, headers: dict[str, str], pid: str, key: str, text: str
) -> Any:
    body = {"text": text, "ticket": {"system": SYSTEM, "key": key}}
    return await http.post(f"/api/projects/{pid}/crs", json=body, headers=headers)


async def test_attaching_keeps_the_typed_text_and_links_the_ticket(
    api: Api, db: Sessions
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    cid = await connect(db, pid)
    await sync(db, pid, cid, ["REQ-1"])
    typed = "Pay 8% on closed deals, net of credits, from next quarter."
    made = await attach(http, ada, pid, "REQ-1", typed)
    assert made.status_code == 202
    cr = (await http.get(f"/api/crs/{made.json()['id']}", headers=ada)).json()
    assert cr["text"] == typed  # the person's words, never the ticket's
    assert cr["external"] == {
        "system": SYSTEM,
        "key": "REQ-1",
        "url": "https://tracker.example/REQ-1",  # the synced row's, not the client's
    }
    after = (await http.get(f"/api/projects/{pid}/tickets", headers=ada)).json()
    assert (after["state"], after["waiting"]) == ("none_waiting", 0)


async def test_attaching_the_same_ticket_again_gives_the_one_cr(
    api: Api, db: Sessions
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    cid = await connect(db, pid)
    await sync(db, pid, cid, ["REQ-1"])
    first = await attach(http, ada, pid, "REQ-1", "Pay 8% on closed deals.")
    again = await attach(
        http, await bearer(http, "eli"), pid, "REQ-1", "Quite another request."
    )
    assert first.status_code == again.status_code == 202
    assert first.json()["id"] == again.json()["id"]  # no second CR, whoever asks
    listed = (await http.get(f"/api/projects/{pid}/crs", headers=ada)).json()
    assert len(listed["rows"]) == 1


async def test_a_ticket_the_project_hasnt_synced_is_refused(
    api: Api, db: Sessions
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    pid = await project_of(http, ada, "Comp")
    cid = await connect(db, pid)
    await sync(db, pid, cid, ["REQ-1"])
    unknown = await attach(http, ada, pid, "REQ-404", "Pay 8%.")
    assert unknown.status_code == 422
    assert "REQ-404 isn't one of the project's synced tickets" in unknown.text
    made = await http.post("/api/projects", json={"name": "Other"}, headers=ada)
    other = str(made.json()["id"])
    await sync(db, other, await connect(db, other), ["REQ-7"])
    across = await attach(http, ada, pid, "REQ-7", "Pay 8%.")
    assert across.status_code == 422  # another project's ticket is out of reach
    wrong_system = await http.post(
        f"/api/projects/{pid}/crs",
        json={"text": "Pay 8%.", "ticket": {"system": "codehost", "key": "REQ-1"}},
        headers=ada,
    )
    assert wrong_system.status_code == 422  # not a ticket system of this project
