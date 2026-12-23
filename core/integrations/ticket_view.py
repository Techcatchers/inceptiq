"""The tickets a request can be attached to (ADR 0011 §5; ADR 0004 §10 row 13, amended
26 Nov 2026), as the API sends them: the project's synced issues that no CR was made
from yet, newest first, for the composer's Attach picker.

Reads stored rows only: nothing here reaches the system, so the picker opens at once
and a connection that needs a reconnect still lists what was last synced. The system
is the connection's plugin ID, a data value; the web names the vendor from
``/api/integrations``, as every other screen does.
"""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from core.db import Session
from core.db.repos import connections
from core.db.repos import tickets as repo
from core.db.rows import ConnectionRow, HealthState
from core.integrations import service
from core.integrations.registry import Registry
from core.integrations.tickets import (
    CATEGORY,
    ExternalRef,
    OutOfScopeError,
    request_text,
)
from inceptiq_sdk.tickets import IssueAttrs

LIMIT = 100
"""Note: tickets per project in the picker, newest ``updated`` first. The picker
filters what it is given, so this is the set a person can search; ``waiting`` says how
many there are in all, and a project that outgrows it wants a search parameter here,
not a bigger payload (each row carries the whole request text)."""

type TicketsState = Literal["ready", "none_waiting", "not_connected"]
"""What the composer's Attach control is: ``ready``, open the picker;
``none_waiting``, a ticket system is connected but nothing is waiting (none synced
yet, or every synced ticket is already a request); ``not_connected``, the project has
no ticket system at all. The web words each one; it never infers the reason from an
empty list."""


class TicketSourceOut(BaseModel):
    """One connected ticket system of the project."""

    connection_id: uuid.UUID
    system: str
    """The plugin's ID, as ``CrOut.external.system`` carries it."""
    enabled: bool
    health: HealthState | None
    """``needs_reconnect``: what was synced is still listed, and newer tickets aren't
    there."""


class TicketOut(BaseModel):
    """One synced ticket no CR was made from."""

    system: str
    """The plugin's ID: with ``key``, the pair the CR records as the request's
    source (``crs.find_external``)."""
    connection_id: uuid.UUID
    key: str
    """Its key in the system, such as ``REQ-1``."""
    resource: str
    """The ticket project it belongs to, as the connection's scope names it."""
    resource_name: str
    """That project's name in the system, for the picker's groups; the ref when the
    grant doesn't name it."""
    summary: str
    """The row's own line."""
    request: str
    """The summary and the description, exactly as a CR made from this ticket would
    hold them (``tickets.request_text``): what the composer fills with. The web never
    joins the two itself, so an attached ticket and a synced one read alike."""
    url: str
    """Where a person opens it."""
    reporter: str | None
    """Who reported it, by display name; ``None`` for an anonymous ticket."""
    updated: AwareDatetime
    """When it last changed in the system: the order this list is in."""
    synced_at: AwareDatetime
    """When INCEPTIQ last read it."""


class TicketsOut(BaseModel):
    state: TicketsState
    sources: list[TicketSourceOut]
    """The project's ticket systems, whether or not any ticket is waiting, so the web
    can name the vendor in either empty state."""
    tickets: list[TicketOut]
    """At most ``limit``, the newest-updated first."""
    waiting: int
    """How many are waiting in all; ``len(tickets)`` when that is under ``limit``."""
    limit: int


def _source(row: ConnectionRow) -> TicketSourceOut:
    return TicketSourceOut(
        connection_id=row.id,
        system=row.plugin_id,
        enabled=row.enabled,
        health=row.health,
    )


def _out(issue: repo.StoredIssue, names: dict[tuple[str, str], str]) -> TicketOut:
    attrs = IssueAttrs.model_validate(issue.attrs)
    return TicketOut(
        system=issue.system,
        connection_id=issue.connection_id,
        key=issue.ref,
        resource=issue.object,
        resource_name=names.get((issue.system, issue.object), issue.object),
        summary=attrs.summary,
        request=request_text(attrs),
        url=attrs.url,
        reporter=attrs.reporter.name if attrs.reporter else None,
        updated=attrs.updated,
        synced_at=issue.observed_at,
    )


def _empty(state: TicketsState, sources: list[TicketSourceOut]) -> TicketsOut:
    return TicketsOut(state=state, sources=sources, tickets=[], waiting=0, limit=LIMIT)


async def _sources(
    session: Session, registry: Registry, project_id: uuid.UUID, system: str | None
) -> list[ConnectionRow]:
    """The project's ticket connections, one system's when ``system`` is given."""
    rows = await connections.list_connections(session, project_id)
    return [
        r
        for r in rows
        if service.category(registry, r.plugin_id) == CATEGORY
        and (system is None or r.plugin_id == system)
    ]


def _scope(rows: list[ConnectionRow]) -> list[tuple[str, str]]:
    """The ``(system, object)`` pairs their scopes hold."""
    return [(r.plugin_id, ref) for r in rows for ref in service.in_scope(r)]


async def attached(
    session: Session,
    registry: Registry,
    project_id: uuid.UUID,
    *,
    system: str,
    key: str,
) -> ExternalRef:
    """The ticket the composer attached, as the CR records it: its URL is the synced
    row's, never the client's. The same scope the picker lists from decides what can
    be attached, and every read takes the project, so another project's ticket, or
    one outside this project's scope, is never reachable.

    An already attached ticket resolves as any other: the CR it belongs to is
    returned by ``intake.submit``, which looks a ticket's CR up by
    ``(project, system, key)``, so this path never opens a second one.

    Raises:
        OutOfScopeError: The project has synced no such ticket.
    """
    rows = await _sources(session, registry, project_id, system)
    attrs = await repo.issue_at(session, project_id, _scope(rows), key)
    if attrs is None:
        msg = f"{key} isn't one of the project's synced tickets"
        raise OutOfScopeError(key, msg)
    return ExternalRef(system=system, key=key, url=attrs.url)


async def listing(
    session: Session, registry: Registry, project_id: uuid.UUID
) -> TicketsOut:
    """The project's waiting tickets. A connection of every ticket system counts,
    switched off or needing a reconnect included: its rows are still readable, and the
    web says why a list is short.
    """
    found = await _sources(session, registry, project_id, None)
    sources = [_source(r) for r in found]
    if not found:
        return _empty("not_connected", sources)
    scope = _scope(found)
    waiting = await repo.count_unattached(session, project_id, scope)
    if not waiting:
        return _empty("none_waiting", sources)
    names = {
        (r.plugin_id, resource.ref): resource.name
        for r in found
        for resource in r.resources or ()
    }
    issues = await repo.unattached(session, project_id, scope, limit=LIMIT)
    return TicketsOut(
        state="ready",
        sources=sources,
        tickets=[_out(issue, names) for issue in issues],
        waiting=waiting,
        limit=LIMIT,
    )
