"""Area → department (ADR 0014 §2) against Postgres, with a scripted model: the
Matcher's pick is cached per area while the project's departments stay the same, the
floors' areas are resolved with every call, a refused pick is ``none``, and a project
with no departments makes no call."""

import json
import uuid

import pytest

from core.agents.testing import scripted
from core.cr import areas
from core.db import session_scope
from core.db.repos import areas as cache
from core.db.repos import business_users, departments, profile
from core.logging import captured
from core.risk.routing import FLOOR_AREAS

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
FLOORS = sorted(FLOOR_AREAS)


def pick(name: str) -> str:
    return json.dumps({"pick": name})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def project(engine_on: None) -> tuple[uuid.UUID, uuid.UUID]:
    """An org and a project whose business users are in Finance and Engineering."""
    del engine_on
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        made = await profile.create_project(session, name="Comp")
        for name, login in (("Finance", "lena"), ("Engineering", "kenji")):
            dept, _ = await departments.create_department(session, org.id, name)
            await business_users.add_business_user(
                session, org.id, made.id, login, [(dept.id, True)], added_by="ada"
            )
        await session.commit()
    return org.id, made.id


async def test_a_pick_is_cached_until_the_projects_departments_change(
    project: tuple[uuid.UUID, uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    org_id, project_id = project
    # the areas in sorted order: invoice.terms, then the three floors
    replies = [pick("finance"), pick("none"), pick("ambiguous"), pick("Engineering")]
    with scripted(monkeypatch, replies) as calls, captured() as logs:
        await areas.resolve(org_id, project_id, ["invoice.terms"])
    assert len(calls) == 4
    async with session_scope() as session:
        got = await areas.read(
            session, project_id, ["invoice.terms", *FLOORS, "sales.pipeline"]
        )
    assert got["invoice.terms"] is not None
    assert got["invoice.terms"].name == "Finance"  # the list's spelling
    assert [got[f] for f in FLOORS[:2]] == [None, None]  # none, ambiguous
    assert got[FLOORS[2]] is not None
    assert (
        got["sales.pipeline"] is None
    )  # never resolved: a miss reads as the requester
    matched = [line["attrs"] for line in logs if line["event"] == "department.matched"]
    assert {"verdict": "department", "cached": False} in matched
    with scripted(monkeypatch, []) as again:  # a hit makes no call
        await areas.resolve(org_id, project_id, ["invoice.terms"])
    assert again == []
    async with session_scope() as session:
        legal, _ = await departments.create_department(session, org_id, "Legal")
        await business_users.add_business_user(
            session, org_id, project_id, "ada", [(legal.id, True)], added_by="ada"
        )
    async with session_scope() as session:
        assert (await areas.read(session, project_id, ["invoice.terms"]))[
            "invoice.terms"
        ] is None
    with scripted(monkeypatch, [pick("Finance")] + [pick("none")] * 3) as redo:
        await areas.resolve(org_id, project_id, ["invoice.terms"])
    assert len(redo) == 4  # the names changed: every area is asked again
    sent = str(redo[0])
    assert "Legal" in sent


async def test_a_pick_off_the_list_twice_is_none_and_logged(
    project: tuple[uuid.UUID, uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    org_id, project_id = project
    replies = [pick("Legal"), pick("Legal")] + [pick("none")] * 3
    with scripted(monkeypatch, replies), captured() as logs:
        await areas.resolve(org_id, project_id, ["invoice.terms"])
    async with session_scope() as session:
        stored = await cache.cached(session, project_id, ["invoice.terms"])
    assert stored["invoice.terms"].verdict == "none"
    refused = [line for line in logs if line["event"] == "department.match_refused"]
    assert [r["error"] for r in refused] == [{"kind": "schema_invalid"}]


async def test_a_project_with_no_departments_makes_no_call(
    engine_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del engine_on
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        empty = await profile.create_project(session, name="Empty")
        await session.commit()
    with scripted(monkeypatch, []) as calls:
        await areas.resolve(org.id, empty.id, ["invoice.terms"])
    assert calls == []
