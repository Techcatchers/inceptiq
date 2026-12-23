"""ADR 0015 §6's close lock against Postgres, two connections at once: a project-wide
re-check (``close_project_signing``, when someone leaves) while a signature closes
another CR of the project. Rows are taken before the project's lock on every path, so
neither waits on the other in a cycle (Postgres would answer 40P01)."""

import asyncio
import uuid

import pytest

from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import loop
from core.cr.tests.simulation_factory import new_contract, new_simulation
from core.db.repos import contracts, crs, profile, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _signing(db: Sessions, project: str) -> str:
    """A CR awaiting approvals, its version approved alone: nothing holds its close."""
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        new = new_contract(sim.id).model_copy(
            update={"approved_alone": True, "approved_alone_level": "Very Low"}
        )
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    return cr_id


async def test_a_project_re_check_and_a_close_never_deadlock(
    committed: Sessions,
) -> None:
    async with committed() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        await session.commit()
    first = await _signing(committed, str(project.id))
    second = await _signing(committed, str(project.id))
    holding = asyncio.Event()

    async def sign_first() -> None:  # as sign_contract: its row, then its close
        async with committed() as session:
            row = await crs.get_cr(session, min(first, second), for_update=True)
            assert row is not None
            holding.set()
            await asyncio.sleep(0.3)  # the re-check now waits on this row
            await loop.close_signing(session, row)
            await session.commit()

    async def re_check() -> None:
        await holding.wait()
        async with committed() as session:
            await loop.close_project_signing(session, uuid.UUID(str(project.id)))
            await session.commit()

    done = await asyncio.wait_for(
        asyncio.gather(sign_first(), re_check(), return_exceptions=True), timeout=20
    )
    assert done == [None, None]  # no 40P01
    async with committed() as session:
        statuses = [(await crs.get_cr(session, i)) for i in sorted((first, second))]
    assert [r.status for r in statuses if r is not None] == [
        "approved_for_dev",
        "approved_for_dev",
    ]
