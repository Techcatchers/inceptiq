"""A viewer the business authorized: with auth on, Val (a viewer)
signs off for IT, so she answers IT's question; she still can't create a CR or reply
on someone else's, and a question that isn't hers stays refused by its handler."""

import uuid

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.db.repos import crs
from core.db.testing import Sessions, grant

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_a_viewer_who_signs_off_answers_and_nothing_else(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, val = await sign_in(http, "sofia"), await sign_in(http, "val")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        await grant(session, cr.org_id, uuid.UUID(project), "val", ["IT"])
        await session.commit()
    it, finance = await plant(
        db, cr_id, [("it.access.x", "IT"), ("comp.cap", "Finance")]
    )
    answered = await http.post(
        f"/api/questions/{it}/answers", json={"option_id": "close"}, headers=val
    )
    assert answered.status_code == 200, answered.text
    refused = await http.post(
        f"/api/questions/{finance}/answers", json={"option_id": "close"}, headers=val
    )
    assert refused.status_code == 403  # the handler: not hers
    created = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=val
    )
    assert created.status_code == 403  # the gate: a viewer creates nothing
    reply = await http.post(
        f"/api/crs/{cr_id}/messages", json={"text": "Looks right"}, headers=val
    )
    assert reply.status_code == 403  # not her CR
