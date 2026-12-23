"""Tickets into CRs with the repositories in memory (ADR 0011 §5): an org of two
mapped people, one ticket connection and a ``TicketItem`` maker, shared by
``test_external`` and ``test_external_edges``. ``acme`` stands in for a ticket system:
core never names a vendor. No database, no network."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import cast

import pytest

from core import queue
from core.cr import external
from core.cr.tests.fixture import person
from core.cr.tests.store import Store
from core.db import Session
from core.db.repos import connections, profile
from core.db.rows import ConnectionRow, IntegrationScope, Project
from core.integrations.tickets import ExternalRef, TicketItem, Who

NO_SESSION = cast("Session", None)
ORG, CONNECTION = uuid.uuid4(), uuid.uuid4()
PROJECT = Project(id=uuid.uuid4(), slug="comp", name="Comp")
SOFIA = person("sofia").model_copy(update={"identities": {"acme": "acc-sofia"}})
LENA = person("lena", "Finance").model_copy(update={"identities": {"acme": "acc-lena"}})
REF = ExternalRef(system="acme", key="REQ-7", url="https://acme.example/browse/REQ-7")
SECRET = "Pay 8% commission on closed deals, net of customer credits."


def make_store(monkeypatch: pytest.MonkeyPatch) -> Store:
    """The repositories, the queue, the connection lookup and the job's session scope,
    answered in memory; the queued keys land in ``Store.queued``."""
    memory = Store(ORG, [SOFIA, LENA])
    memory.install(monkeypatch)

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    async def by_id(_s: object, cid: uuid.UUID) -> ConnectionRow | None:
        return connection() if cid == CONNECTION else None

    async def get_project(_s: object, org: uuid.UUID, pid: uuid.UUID) -> Project:
        assert (org, pid) == (ORG, PROJECT.id)
        return PROJECT

    @asynccontextmanager
    async def scope() -> AsyncGenerator[None]:
        yield

    monkeypatch.setattr(queue, "enqueue", enqueue)
    monkeypatch.setattr(connections, "connection_by_id", by_id)
    monkeypatch.setattr(profile, "get_project", get_project)
    monkeypatch.setattr(external, "session_scope", scope)
    return memory


def connection() -> ConnectionRow:
    now = datetime(2026, 11, 15, tzinfo=UTC)
    return ConnectionRow(
        id=CONNECTION,
        org_id=ORG,
        project_id=PROJECT.id,
        plugin_id="acme",
        plugin_version="0.1.0",
        external_id="acc-admin",
        account="Admin",
        config={},
        scopes=[],
        manage_url=None,
        health="ok",
        health_detail="",
        checked_at=None,
        resources=None,
        resources_at=None,
        created_by="admin",
        created_at=now,
        tenant=None,
        reconnect_requested_by=None,
        reconnect_requested_at=None,
        scope=IntegrationScope(),
        enabled=True,
        sync={},
    )


def item(kind: str, by: str | None = "acc-sofia", **extra: object) -> TicketItem:
    who = Who(account=by, name="Someone") if by else None
    values: dict[str, object] = {
        "connection_id": CONNECTION,
        "ref": REF,
        "kind": kind,
        "text": SECRET,
        "author": None if kind == "opened" else who,
        "reporter": Who(account="acc-sofia", name="Sofia"),
        "dedupe": f"acme:REQ-7@{kind}",
    }
    return TicketItem.model_validate(values | extra)


def at(store: Store, cr_id: str, status: str) -> None:
    store.crs[cr_id] = store.crs[cr_id].model_copy(update={"status": status})
