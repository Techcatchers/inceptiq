"""``intake.submit`` by ticket against Postgres (ADR 0011 §5): a lost race on the
partial unique index answers with the winner as not new, and leaves the session
usable. ``acme`` stands in for a ticket system.

NEEDS migration ``0010_tickets`` (the tickets branch, ADR 0011)."""

import uuid

import pytest

from core.cr import intake
from core.db import Session
from core.db.cr_rows import CrRow
from core.db.repos import crs
from core.db.testing import Sessions
from core.db.tests.test_cr_external import TICKET, create
from core.db.tests.test_cr_repos import setup
from core.integrations.tickets import ExternalRef

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_submit_by_ticket_survives_a_lost_race(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lookup misses (another request inserted a moment ago), the insert hits the
    index, and ``submit`` answers with the winner as not new."""
    org_id, project, owner = await setup(db)
    ref = ExternalRef(system="acme", key="REQ-7", url=TICKET[2])
    async with db() as session:
        winner, new = await intake.submit(
            session, org_id, project, owner, "Pay 8%", None, external=ref
        )
        await session.commit()
    assert new
    real = crs.find_external
    calls = 0

    async def blind(
        session: Session, project_id: uuid.UUID, system: str, key: str
    ) -> CrRow | None:  # the first lookup misses, as in a race
        nonlocal calls
        calls += 1
        if calls == 1:
            return None
        return await real(session, project_id, system, key)

    monkeypatch.setattr(crs, "find_external", blind)
    async with db() as session:
        got, new = await intake.submit(
            session, org_id, project, owner, "Pay 8%", None, external=ref
        )
        assert (got.id, new) == (winner.id, False)
        again = await create(session, (org_id, project, owner), None)  # still usable
        await session.commit()
    assert again.id != winner.id
