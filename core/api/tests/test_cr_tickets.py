"""A ticket pasted into the composer (ADR 0011 §5), against Postgres: the CR is made
from the ticket's text, owned by whoever pasted it, and given again on a second paste;
a ticket outside the scope is a 422; plain text is a plain request. ``tickets.resolve``
is stood in for. ``acme`` stands in for a ticket system.

Also: a client's ``Idempotency-Key`` shaped like a ticket never reaches the ticket's
CR, and a paste is the same CR however it is sent.

NEEDS migration ``0010_tickets`` (the tickets branch, ADR 0011): without it the ``cr``
table has no ``external_*`` columns and these fail."""

import uuid

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.db.rows import Project
from core.db.testing import Sessions
from core.integrations import tickets
from core.integrations.registry import Registry
from core.integrations.tickets import ExternalRef, OutOfScopeError, TicketItem, Who

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
URL = "https://acme.example/browse/REQ-7"


@pytest.fixture(autouse=True)
def resolve(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(
        registry: Registry, project: Project, text: str
    ) -> TicketItem | None:
        del registry, project
        if text == "REQ-9":
            raise OutOfScopeError("REQ-9", "REQ-9 isn't in the project's Acme scope")
        if text not in {"REQ-7", URL}:
            return None
        return TicketItem(
            connection_id=uuid.uuid4(),
            ref=ExternalRef(system="acme", key="REQ-7", url=URL),
            kind="opened",
            text=TEXT,
            author=None,
            reporter=Who(account="acc-x", name="X"),
            dedupe="acme:REQ-7",
        )

    monkeypatch.setattr(tickets, "resolve", fake)


async def test_a_pasted_ticket_is_the_pasters_cr_once(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    url = f"/api/projects/{project}/crs"
    first = await http.post(url, json={"text": "REQ-7"}, headers=sofia)
    again = await http.post(url, json={"text": URL}, headers=lena)
    assert first.status_code == again.status_code == 202
    assert first.json()["id"] == again.json()["id"]
    cr_id = first.json()["id"]
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert (cr["text"], cr["owner"]["display_name"]) == (TEXT, "sofia")
    assert cr["external"] == {"system": "acme", "key": "REQ-7", "url": URL}
    talk = (await http.get(f"/api/crs/{cr_id}/conversation", headers=sofia)).json()
    assert (talk[0]["source_system"], talk[0]["read"]) == ("acme", True)
    await plant(db, cr_id, [("comp.policy.by", "Finance")])
    reply = await http.post(
        f"/api/crs/{cr_id}/messages", json={"text": "Close date"}, headers=sofia
    )
    assert (reply.json()["source_system"], reply.json()["read"]) == (None, True)


async def test_out_of_scope_is_422_and_plain_text_is_a_request(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    refused = await http.post(url, json={"text": "REQ-9"}, headers=sofia)
    assert refused.status_code == 422
    assert "REQ-9 isn't in the project's Acme scope" in refused.text
    plain = await http.post(
        url, json={"text": TEXT}, headers=sofia | {"Idempotency-Key": "k1"}
    )
    reused = await http.post(
        url, json={"text": "REQ-7"}, headers=sofia | {"Idempotency-Key": "k1"}
    )
    assert reused.status_code == 422  # the key made another request
    cr = (await http.get(f"/api/crs/{plain.json()['id']}", headers=sofia)).json()
    assert (cr["text"], cr["external"]) == (TEXT, None)


async def test_a_client_key_shaped_like_a_ticket_never_returns_its_cr(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    url = f"/api/projects/{project}/crs"
    pasted = await http.post(url, json={"text": "REQ-7"}, headers=sofia)
    assert pasted.status_code == 202
    forged = await http.post(
        url, json={"text": TEXT}, headers=lena | {"Idempotency-Key": "acme:REQ-7"}
    )
    assert forged.status_code == 202
    assert forged.json()["id"] != pasted.json()["id"]
    replay = await http.post(
        url, json={"text": TEXT}, headers=lena | {"Idempotency-Key": "acme:REQ-7"}
    )
    assert replay.json()["id"] == forged.json()["id"]  # the key still replays its own
    other = await http.post(
        url, json={"text": "Other"}, headers=sofia | {"Idempotency-Key": "acme:REQ-7"}
    )
    assert other.status_code == 422  # a used key, another request: as before
    cr = (await http.get(f"/api/crs/{forged.json()['id']}", headers=lena)).json()
    assert (cr["external"], cr["owner"]["display_name"]) == (None, "lena")


async def test_the_same_paste_is_the_same_cr_however_it_is_sent(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    ids = {
        (await http.post(url, json={"text": text}, headers=sofia | extra)).json()["id"]
        for text, extra in [
            ("REQ-7", {}),
            ("REQ-7", {}),
            (URL, {}),
            ("REQ-7", {"Idempotency-Key": "k-1"}),
        ]
    }
    assert len(ids) == 1
    listed = (await http.get(url, headers=sofia)).json()["rows"]
    assert len(listed) == 1


async def test_a_paste_whose_key_was_used_for_another_request_is_422(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    plain = await http.post(
        url, json={"text": "Something else"}, headers=sofia | {"Idempotency-Key": "k"}
    )
    clash = await http.post(
        url, json={"text": "REQ-7"}, headers=sofia | {"Idempotency-Key": "k"}
    )
    assert plain.status_code == 202
    assert clash.status_code == 422
    after = await http.post(url, json={"text": "REQ-7"}, headers=sofia)
    assert after.status_code == 202  # the refusal made no CR from the ticket
    assert after.json()["id"] != plain.json()["id"]
