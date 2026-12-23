"""The composer's waiting tickets, without a database (ADR 0011 §5): the three states,
the order the rows arrive in, and what each row carries. The repository and the
connections are stood in for; ``acme`` stands in for a ticket system."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from core.db import Session
from core.db.repos import connections
from core.db.repos import tickets as repo
from core.db.rows import ConnectionRow, IntegrationScope
from core.integrations import service, ticket_view
from core.integrations.registry import Registry
from core.integrations.tests.tickets import SAM, issue
from core.integrations.tickets import OutOfScopeError
from inceptiq_sdk import Resource
from inceptiq_sdk.tickets import IssueAttrs

pytestmark = pytest.mark.anyio
SYSTEM = "acme"
REF = "site-1/REQ"
READ_AT = datetime(2026, 11, 26, 9, tzinfo=UTC)
PROJECT = uuid.uuid4()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def connection(*, plugin_id: str = SYSTEM, named: bool = True) -> ConnectionRow:
    return ConnectionRow(
        id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        project_id=PROJECT,
        plugin_id=plugin_id,
        plugin_version="0.1.0",
        external_id="u",
        account="a",
        config={},
        scopes=[],
        manage_url=None,
        health="ok",
        health_detail="",
        checked_at=READ_AT,
        resources=[Resource(ref=REF, name="Requests")] if named else [],
        resources_at=READ_AT,
        created_by="ada",
        created_at=READ_AT,
        tenant=None,
        reconnect_requested_by=None,
        reconnect_requested_at=None,
        scope=IntegrationScope(resources=[REF]),
        enabled=True,
        sync={},
    )


def stored(key: str, *, minute: int, row: ConnectionRow) -> repo.StoredIssue:
    node = issue(
        key, summary=f"Summary of {key}", text=f"Description of {key}.", minute=minute
    )
    return repo.StoredIssue(
        system=row.plugin_id,
        connection_id=row.id,
        object=REF,
        ref=key,
        attrs=node.attrs,
        observed_at=READ_AT + timedelta(minutes=minute),
    )


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch):
    """``rows`` are the project's connections, ``waiting`` what the repository holds."""
    held: dict[str, Any] = {"rows": [], "waiting": []}

    async def list_connections(
        session: Session, project_id: uuid.UUID
    ) -> list[ConnectionRow]:
        del session, project_id
        return list(held["rows"])

    async def count(
        session: Session, project_id: uuid.UUID, scope: Sequence[tuple[str, str]]
    ) -> int:
        del session, project_id
        return len([i for i in held["waiting"] if (i.system, i.object) in set(scope)])

    async def unattached(
        session: Session,
        project_id: uuid.UUID,
        scope: Sequence[tuple[str, str]],
        *,
        limit: int,
    ) -> list[repo.StoredIssue]:
        del session, project_id
        rows = [i for i in held["waiting"] if (i.system, i.object) in set(scope)]
        return rows[:limit]

    async def issue_at(
        session: Session,
        project_id: uuid.UUID,
        scope: Sequence[tuple[str, str]],
        key: str,
    ) -> IssueAttrs | None:
        del session, project_id
        held_now = set(scope)
        rows = [
            i
            for i in held["waiting"]
            if (i.system, i.object) in held_now and i.ref == key
        ]
        return IssueAttrs.model_validate(rows[0].attrs) if rows else None

    def category(registry: Registry, plugin_id: str) -> str | None:
        del registry
        return "tickets" if plugin_id == SYSTEM else None

    monkeypatch.setattr(connections, "list_connections", list_connections)
    monkeypatch.setattr(repo, "count_unattached", count)
    monkeypatch.setattr(repo, "unattached", unattached)
    monkeypatch.setattr(repo, "issue_at", issue_at)
    monkeypatch.setattr(service, "category", category)
    return held


async def listing(world: dict[str, Any]) -> ticket_view.TicketsOut:
    del world
    session = cast(Session, object())
    return await ticket_view.listing(session, Registry.load((), {}), PROJECT)


async def test_no_ticket_system_is_not_connected(world: dict[str, Any]) -> None:
    world["rows"] = [connection(plugin_id="codehost")]  # a connection of another kind
    got = await listing(world)
    assert (got.state, got.sources, got.tickets, got.waiting) == (
        "not_connected",
        [],
        [],
        0,
    )


async def test_a_connected_system_with_nothing_waiting_still_names_itself(
    world: dict[str, Any],
) -> None:
    row = connection()
    world["rows"] = [row]
    got = await listing(world)
    assert (got.state, got.waiting, got.tickets) == ("none_waiting", 0, [])
    assert [(s.system, s.connection_id, s.health) for s in got.sources] == [
        (SYSTEM, row.id, "ok")
    ]


async def test_a_waiting_ticket_carries_the_text_the_composer_fills_with(
    world: dict[str, Any],
) -> None:
    row = connection()
    world["rows"] = [row]
    world["waiting"] = [stored("REQ-3", minute=2, row=row)]
    got = await listing(world)
    assert (got.state, got.waiting, got.limit) == ("ready", 1, ticket_view.LIMIT)
    (ticket,) = got.tickets
    assert (ticket.system, ticket.key, ticket.connection_id) == (
        "acme",
        "REQ-3",
        row.id,
    )
    assert (ticket.resource, ticket.resource_name) == (REF, "Requests")
    assert ticket.summary == "Summary of REQ-3"
    assert ticket.request == "Summary of REQ-3\n\nDescription of REQ-3."
    assert (ticket.reporter, ticket.url) == (SAM.name, "https://tracker.example/REQ-3")
    assert ticket.synced_at == READ_AT + timedelta(minutes=2)
    assert ticket.updated == datetime(2026, 11, 15, 9, 2, tzinfo=UTC)


async def test_a_ticket_project_the_grant_doesnt_name_falls_back_to_its_ref(
    world: dict[str, Any],
) -> None:
    row = connection(named=False)
    world["rows"] = [row]
    world["waiting"] = [stored("REQ-1", minute=0, row=row)]
    (ticket,) = (await listing(world)).tickets
    assert ticket.resource_name == REF


async def attached(world: dict[str, Any], *, system: str, key: str):
    del world
    session = cast(Session, object())
    return await ticket_view.attached(
        session, Registry.load((), {}), PROJECT, system=system, key=key
    )


async def test_an_attached_ticket_takes_its_url_from_the_synced_row(
    world: dict[str, Any],
) -> None:
    row = connection()
    world["rows"] = [row]
    world["waiting"] = [stored("REQ-3", minute=2, row=row)]
    ref = await attached(world, system=SYSTEM, key="REQ-3")
    assert (ref.system, ref.key) == (SYSTEM, "REQ-3")
    assert ref.url == "https://tracker.example/REQ-3"  # the row's, not a caller's


@pytest.mark.parametrize(
    ("system", "key"),
    [(SYSTEM, "REQ-404"), ("codehost", "REQ-3")],
)
async def test_a_ticket_the_project_hasnt_synced_is_refused(
    world: dict[str, Any], system: str, key: str
) -> None:
    """An unknown key, and a system that isn't one of the project's ticket
    connections: neither can be attached."""
    row = connection()
    world["rows"] = [row]
    world["waiting"] = [stored("REQ-3", minute=2, row=row)]
    with pytest.raises(OutOfScopeError, match="synced tickets"):
        await attached(world, system=system, key=key)
