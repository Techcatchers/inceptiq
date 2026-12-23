"""A world for the explore stage's integration tests (ADR 0007): committed rows in the
scratch schema, a code connection to one synthetic repo with its ``text.db`` in a
temporary index cache (ADR 0018) and its graph, and a fake sync that the test controls. No git, no network,
no model: the tests script it."""

import dataclasses
import json
import os
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue, SecretStr

from core import queue, redis
from core.agents.logiq.tests.cr1042 import TEXT
from core.cr import explore_map
from core.cr.bundle import load
from core.cr.loop import current_fingerprint
from core.cr.tests.fixture import NAMES
from core.db import Session, session_scope
from core.db.repos import connections, crs, graph, profile
from core.db.rows import (
    ConnectionRow,
    IntegrationScope,
    NewAuthor,
    NewConnection,
    NewNode,
)
from core.db.testing import DEFAULT_PICKS, departments_named, grant, match
from core.integrations import sync_queue
from core.integrations.registry import Registry
from core.risk.routing import FLOOR_AREAS
from core.tests.conftest import ast_nodes
from core.tests.index_cache import seed

REPO = "acme/billing"
SHA = "a" * 40
NET = f"{REPO}:app/commission/rates.py#net_of_credits"
DEPARTMENTS = {
    "sofia": [],
    "lena": ["Finance"],
    "tomas": ["Finance"],
    "kenji": ["Engineering"],
}


@dataclass(frozen=True)
class _Manifest:
    id: str
    category: str


class _Registry:
    """What the stage asks of the registry: which plugins hold code."""

    def manifests(self) -> list[_Manifest]:
        return [_Manifest("toy", "code"), _Manifest("plan", "planning")]

    def line_url(
        self,
        plugin_id: str,
        ref: str,
        sha: str,
        path: str,
        start: int | None = None,
        end: int | None = None,
    ) -> str | None:
        del plugin_id, start, end
        return f"https://code.test/{ref}/blob/{sha}/{path}"


@dataclass
class World:
    org_id: uuid.UUID
    project_id: uuid.UUID
    people: dict[str, uuid.UUID]
    syncs: list[str]
    """The repos the fake sync was asked to sync."""
    finish_syncs: bool = True


async def _clear_redis() -> None:
    stale = await redis.connect(os.environ["REDIS_URL"])
    await stale.flushdb()  # pyright: ignore[reportUnknownMemberType] - test db only
    await stale.aclose()


PICKS = {**DEFAULT_PICKS, **dict.fromkeys(FLOOR_AREAS)}
"""The Matcher's cached picks: the default departments, and no floor matched, so no
job makes a model call for them."""


async def make_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    await _clear_redis()
    await queue.connect(os.environ["REDIS_URL"])
    clock = [0.0]

    async def tick(seconds: float) -> None:
        clock[0] += seconds  # the wait's sleep advances a fake clock: no real waiting

    monkeypatch.setattr(explore_map, "_clock", lambda: clock[0])
    monkeypatch.setattr(explore_map, "_sleep", tick)
    explore_map.configure(cast("Registry", _Registry()))
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        people: dict[str, uuid.UUID] = {}
        for login, names in DEPARTMENTS.items():
            person = await profile.ensure_person(
                session, login=login, app_role="editor", seen=False
            )
            assert person is not None
            await grant(session, org.id, project.id, login, names)
            people[login] = person.id
        await match(session, org.id, project.id, PICKS)
    world = World(org.id, project.id, people, [])

    async def fake_sync(
        session: Session, row: ConnectionRow, refs: Sequence[str], **_: object
    ) -> tuple[list[str], list[str]]:
        """``enqueue_syncs``: marks each repo, and finishes it at once when asked."""
        world.syncs += list(refs)
        done: dict[str, JsonValue] = {"status": "unchanged", "sha": SHA, "error": None}
        queued: dict[str, JsonValue] = {"status": "queued"}
        patch = done if world.finish_syncs else queued
        for ref in refs:
            await connections.set_sync(session, row.project_id, row.id, ref, patch)
        await session.commit()
        return list(refs), []

    monkeypatch.setattr(sync_queue, "enqueue_syncs", fake_sync)
    return world


async def connect(
    world: World, tree: Path, *, plugin_id: str = "toy", health: str = "ok"
) -> uuid.UUID:
    """A code connection to ``REPO``, switched on, with its index and graph loaded."""
    async with session_scope() as session:
        row = await connections.upsert_connection(
            session,
            project_id=world.project_id,
            plugin_id=plugin_id,
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u",
                account="a",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
                access_token=SecretStr("t"),
                refresh_token=SecretStr("r"),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                refresh_expires_at=None,
            ),
            created_by="ada",
        )
        await connections.put_scope(
            session,
            world.project_id,
            row.id,
            scope=IntegrationScope(resources=[REPO]),
            enabled=True,
        )
        if health != "ok":
            await connections.mark_needs_reconnect(session, row.id, "expired")
        ids = await graph.upsert_authors(
            session,
            world.org_id,
            [
                NewAuthor(
                    identity_key="k-vendor", display_name="Vendor Dev", person_id=None
                )
            ],
        )
        await graph.load(
            session,
            org_id=world.org_id,
            project_id=world.project_id,
            connection_id=row.id,
            system=plugin_id,
            object_=REPO,
            sha=SHA,
            observed_at=datetime.now(UTC),
            nodes=_nodes(tree, ids["k-vendor"]),
            edges=[],
        )
    seed(tree, ast_nodes(tree), world.project_id, row.id, REPO, SHA)
    return row.id


def _nodes(tree: Path, author_id: int) -> list[NewNode]:
    facts: dict[str, dict[str, JsonValue]] = {
        "app/commission/rates.py": {
            "churn_365d": 14,
            "fix_commits_365d": 3,
            "test_files": ["tests/test_net_of_credits.py"],
            "top_authors": [{"author_id": author_id, "commits": 5}],
            "commit": SHA,
        },
        "app/commission/payout.py": {
            "churn_365d": 2,
            "fix_commits_365d": 0,
            "test_files": [],
            "commit": SHA,
        },
    }
    out: list[NewNode] = []
    for n in ast_nodes(tree):
        attrs = facts.get(n.path, {}) if n.kind == "file" else {}
        if n.ref.endswith("#net_of_credits"):
            attrs = {"call_sites": 7}
        out.append(NewNode.model_validate(dataclasses.asdict(n) | {"attrs": attrs}))
    return out


async def new_cr(
    world: World,
    status: str = "ready_to_explore",
    auto_route: Sequence[str] = NAMES,
) -> str:
    """CR-1042 as LOGIQ left it: understood, scored, every question answered. Every
    department named in ``auto_route`` is picked (all, by default; ADR 0010 §4), so
    the code's questions go straight to their sign-off people."""
    async with session_scope() as session:
        cr = await crs.create_cr(
            session,
            org_id=world.org_id,
            project_id=world.project_id,
            owner_id=world.people["sofia"],
            title="Pay 8% commission",
            text=TEXT,
            status=status,
            idempotency_key=None,
            auto_route_departments=await departments_named(
                session, world.org_id, auto_route
            ),
        )
        await crs.update_cr(
            session,
            cr.id,
            change_type="logic_change",
            facts={
                "employee_pay": {"value": True, "quote": "commission"},
                "financial_reporting": {"value": True, "quote": "Pay 8% commission"},
            },
        )
        fresh = await crs.get_cr(session, cr.id)
        assert fresh is not None
        fp = current_fingerprint(await load(session, fresh))
        await crs.update_cr(session, cr.id, fingerprint=fp)
    return cr.id


def link_reply(*areas: tuple[str, list[str]], terms: Sequence[str] = ()) -> str:
    """A reply of LOGIQ's Linker (ADR 0016 §1): its areas (label, refs) and terms."""
    return json.dumps(
        {
            "areas": [
                {"label": lb, "refs": refs, "why": "It nets."} for lb, refs in areas
            ],
            "terms": list(terms),
        }
    )


NO_LINK = link_reply()
"""The Linker adds nothing, so the text ranks alone, as before ADR 0016."""


def note_reply(
    *ambiguities: dict[str, object], ref: str = NET, lines: Sequence[int] = (9, 12)
) -> str:
    """An Explorer reply: one note on ``ref`` and the given ambiguities."""
    return json.dumps(
        {
            "notes": [
                {
                    "ref": ref,
                    "changes": "likely",
                    "why": "It nets each credit from the amount before the rate applies.",
                    "lines": list(lines),
                }
            ],
            "ambiguities": list(ambiguities),
        }
    )


def code_question(*, blocking: bool) -> dict[str, object]:
    return {
        "detector": "code_conflict",
        "phrase": "net of customer credits",
        "key": "finance.credits.per_invoice",
        "scope": {},
        "question": "Should credits be netted per invoice or per deal?",
        "why": "The code nets them one invoice at a time.",
        "blocking": blocking,
        "decides": "rule",
        "options": [
            {"id": "per_invoice", "text": "Per invoice, as the code does"},
            {"id": "per_deal", "text": "Per deal"},
        ],
        "ref": NET,
        "lines": [11, 12],
    }
