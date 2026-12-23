"""The CR loop's ticket helpers without a database (ADR 0011 §4 to §6): the intake rule
checked on save, the paste resolved, and the held list joined from stored rows. The
repositories and the plugin are stand-ins."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import pytest

from core.db.rows import IntakeRule, IntegrationScope, Project
from core.integrations import service, tickets
from core.integrations.tests.test_ticket_sync_unit import ROW
from core.integrations.tests.tickets import LENA, Tracker, issue
from inceptiq_sdk import Manifest
from inceptiq_sdk.tickets import IssueAttrs

pytestmark = pytest.mark.anyio
NOW = datetime(2026, 11, 15, 10, tzinfo=UTC)
PROJECT = Project(id=ROW.project_id, slug="comp", name="Comp")
REF = "site-1/REQ"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def category(name: str) -> Any:
    def found(registry: object, plugin_id: str) -> str:
        del registry, plugin_id
        return name

    return found


class Counting(Tracker):
    async def matches(self, resource: str, filter: str) -> int:
        del filter
        return {REF: 4, "site-1/DISP": 2}[resource]


class Plugins:
    """The registry's surface the helpers use."""

    def modes(self) -> dict[str, str]:
        return {"toy": "live"}

    def ticket_key(self, plugin_id: str, text: str) -> str | None:
        del plugin_id
        key = text.rpartition("/")[2]
        return key if key.startswith("REQ-") else None

    def manifests(self) -> list[Manifest]:
        return [Manifest.model_validate(MANIFEST)]


MANIFEST: dict[str, Any] = {
    "id": "toy",
    "name": "Tracker",
    "version": "0.1.0",
    "publisher": "t",
    "description": "d",
    "icon": "t.svg",
    "homepage": "https://t.example",
    "category": "tickets",
    "capabilities": ["export_transactions"],
    "auth": "oauth2",
    "freshness": "scheduled",
    "data_classes": ["pii"],
    "min_core_version": "0.1.0",
    "scopes": {"required": ["read"]},
    "config_schema": {"type": "object"},
}


@pytest.fixture
def tracker(monkeypatch: pytest.MonkeyPatch) -> Counting:
    found = Counting()
    found.put(issue("REQ-1", reporter=LENA))

    async def opened(registry: object, row: object) -> Counting:
        del registry, row
        return found

    monkeypatch.setattr(service, "open_connection", opened)
    monkeypatch.setattr(service, "category", category("tickets"))
    return found


async def test_saving_a_rule_sets_since_and_saved_by_and_counts_every_project(
    tracker: Counting,
) -> None:
    del tracker
    scope = IntegrationScope(
        resources=[REF, "site-1/DISP"], intake=IntakeRule(filter="labels = x")
    )
    first = await tickets.check_intake(Plugins(), ROW, scope, now=NOW, by="ada")  # type: ignore[arg-type]
    assert first.intake == IntakeRule(
        filter="labels = x", since=NOW, matches=6, saved_by="ada"
    )
    saved = ROW.model_copy(update={"scope": first})
    later = datetime(2026, 11, 16, tzinfo=UTC)
    again = await tickets.check_intake(Plugins(), saved, scope, now=later, by="eve")  # type: ignore[arg-type]
    assert (again.intake.since, again.intake.saved_by) == (NOW, "ada")  # type: ignore[union-attr]
    other = scope.model_copy(update={"intake": IntakeRule(filter="labels = y")})
    moved = await tickets.check_intake(Plugins(), saved, other, now=later, by="eve")  # type: ignore[arg-type]
    assert (moved.intake.since, moved.intake.saved_by) == (later, "eve")  # type: ignore[union-attr]
    plain = IntegrationScope(resources=[REF])
    assert await tickets.check_intake(Plugins(), ROW, plain, now=NOW, by="a") == plain  # type: ignore[arg-type]


async def test_a_rule_on_another_category_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "category", category("code"))
    scope = IntegrationScope(resources=[REF], intake=IntakeRule(filter="x"))
    with pytest.raises(ValueError, match="only a tickets connection"):
        await tickets.check_intake(Plugins(), ROW, scope, now=NOW, by=None)  # type: ignore[arg-type]


async def test_a_paste_resolves_in_scope_or_is_refused(
    tracker: Counting, monkeypatch: pytest.MonkeyPatch
) -> None:
    del tracker
    sessions: list[Session] = []

    @asynccontextmanager
    async def scope() -> AsyncGenerator[Session]:
        sessions.append(Session())
        yield sessions[-1]

    async def listed(s: object, project_id: uuid.UUID) -> list[object]:
        del s
        assert project_id == PROJECT.id
        return [ROW]

    monkeypatch.setattr(tickets, "session_scope", scope)
    monkeypatch.setattr(tickets.connections, "list_connections", listed)
    found = await tickets.resolve(Plugins(), PROJECT, "REQ-1")  # type: ignore[arg-type]
    assert found is not None
    assert (found.kind, found.ref.key, found.ref.system, found.dedupe) == (
        "opened",
        "REQ-1",
        "toy",
        "toy:REQ-1",
    )
    assert (found.text, found.reporter, found.connection_id) == (
        "Pay 8% on closed deals\n\nNet of credits.",
        LENA,
        ROW.id,
    )
    assert await tickets.resolve(Plugins(), PROJECT, "Pay 8%") is None  # type: ignore[arg-type]
    same_site = "https://tracker.example/REQ-1"
    assert await tickets.resolve(Plugins(), PROJECT, same_site) == found  # type: ignore[arg-type]
    elsewhere = "https://other.example/browse/REQ-1"  # the same key, another site
    with pytest.raises(tickets.OutOfScopeError):
        await tickets.resolve(Plugins(), PROJECT, elsewhere)  # type: ignore[arg-type]
    with pytest.raises(tickets.OutOfScopeError, match="REQ-9 isn't in the") as exc:
        await tickets.resolve(Plugins(), PROJECT, "REQ-9")  # type: ignore[arg-type]
    assert exc.value.key == "REQ-9"


class Session:
    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


async def test_the_held_list_joins_the_stored_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored = {"REQ-1": IssueAttrs.model_validate(issue("REQ-1", reporter=LENA).attrs)}

    async def issues(*args: object) -> dict[str, IssueAttrs]:
        del args
        return stored

    monkeypatch.setattr(tickets.repo, "issues", issues)
    since = "2026-11-15T09:30:00+00:00"
    held = [
        {"key": "REQ-1", "reason": "unmapped_reporter", "held_since": since},
        {"key": "REQ-7", "reason": "unmapped_reporter", "held_since": since},
    ]
    row = ROW.model_copy(update={"sync": {"resources": {REF: {"held": held}}}})
    (one,) = await tickets.held(Session(), row)  # type: ignore[arg-type]  # REQ-7's row went
    assert one == tickets.HeldIssue(
        resource=REF,
        key="REQ-1",
        summary="Pay 8% on closed deals",
        url="https://tracker.example/REQ-1",
        reporter_name="Lena Brandt",
        reporter_account="acc-lena",
        reason="unmapped_reporter",
        held_since=datetime.fromisoformat(since),
    )
    assert await tickets.held(Session(), ROW) == []  # type: ignore[arg-type]
