"""``Store.install``: point the CR repositories' calls at an in-memory ``Store``, give
the jobs a no-op session scope, and record PROTOLAB's enqueue instead of queueing it."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import pytest

from core.cr import (
    areas,
    explore,
    explore_link,
    explore_map,
    explore_plan,
    intake,
    prototype,
    understand,
)
from core.db.cr_rows import CrRow
from core.db.repos import (
    business_users,
    connections,
    contracts,
    crs,
    decisions,
    departments,
    examples,
    explorations,
    plan,
    profile,
    questions,
    simulations,
)

if TYPE_CHECKING:
    from core.cr.tests.store import Store

REPOS: tuple[tuple[object, tuple[str, ...]], ...] = (
    (
        crs,
        (
            "create_cr",
            "lock_project_closes",
            "get_cr",
            "find_cr",
            "find_external",
            "update_cr",
            "add_event",
            "list_events",
            "put_slots",
            "add_risk",
            "latest_risk",
            "open_run",
            "latest_run",
            "finish_run",
            "unfinished_runs",
            "list_slots",
            "list_runs",
        ),
    ),
    (
        questions,
        (
            "add_question",
            "list_questions",
            "get_question",
            "update_question",
            "open_for",
            "add_answer",
            "list_answers",
        ),
    ),
    (
        decisions,
        ("add_decision", "get_decisions", "by_key", "set_status", "supersede", "keys"),
    ),
    (examples, ("list_examples",)),
    (simulations, ("latest", "open_on")),
    (contracts, ("current", "closed")),
    (
        explorations,
        (
            "list_explorations",
            "waiting_crs",
            "start",
            "update_exploration",
            "finish",
            "record_run",
        ),
    ),
    (connections, ("list_connections",)),
    (plan, ("plan_graph",)),
    (profile, ("list_people", "org_settings", "project_settings")),
    (business_users, ("list_members", "member")),
    (departments, ("list_departments",)),
    (areas, ("picks", "resolve")),
)
"""Each repository module, and the calls the store answers for it, by name."""
SCOPED = (understand, intake, explore, explore_link, explore_map, explore_plan)
"""The jobs that open their own sessions."""


def install(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    for module, names in REPOS:
        for name in names:
            monkeypatch.setattr(module, name, getattr(store, name))

    @asynccontextmanager
    async def scope() -> AsyncGenerator[None]:
        yield

    for module in SCOPED:
        monkeypatch.setattr(module, "session_scope", scope)

    async def simulate(cr: CrRow, **_: Any) -> bool:
        store.queued.append(cr.id)  # PROTOLAB queued after the commit
        return True

    monkeypatch.setattr(prototype, "enqueue_if_needed", simulate)
