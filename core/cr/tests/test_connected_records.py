"""The connected database as PROTOLAB's record source, end to end (ADR 0012 §3a, ADR
0013 §8) on the scratch Postgres: an uploaded file connected through the registry, its
table indexed, then the simulate job with the model scripted to answer a
``record_query``. The rows read are stored with the connection's provenance and label,
and no row value reaches any model prompt. The sandbox is the pipeline tests' stand-in;
the code system is the test world's one function."""

import json
import sqlite3
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import pytest

from core import llm
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.schemas import Record
from core.agents.protolab.tests.world import SYSTEM, TO_BE, frame_dict, logic
from core.agents.testing import scripted_by_alias
from core.cr import explore_map, keep, prototype, sim_view
from core.cr.answers import Refused
from core.cr.bundle import Bundle
from core.cr.prototype import inputs
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from core.db import new_session, session_scope
from core.db.cr_rows import CrRow, NewQuestion
from core.db.repos import connections, crs, profile, questions, simulations
from core.db.rows import IntegrationScope
from core.integrations import Registry, credentials, service, sync, sync_queue
from core.integrations.netguard import Guard

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("k3"),  # k = 3, as written
]
FP = "c" * 64
INV = "main.invoice"
ROWS = [
    ("SI-1", "4321.09", "0.00", "paid"),
    ("SI-2", "1567.25", "250.75", "unpaid"),
    ("SI-3", "800.00", "0.00", "paid"),
]
SEEN_ONLY_IN_ROWS = ("4321.09", "432109", "1567.25", "156725", "250.75", "25075")
OPTIONS = [
    {"id": "net", "text": "Net of credits"},
    {"id": "gross", "text": "Gross amount"},
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _file() -> bytes:
    """A business's invoices as an uploaded file, built in memory (synthetic)."""
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE invoice (name TEXT PRIMARY KEY, net_total NUMERIC(12, 2) NOT"
        " NULL, credits NUMERIC(12, 2) NOT NULL, status TEXT NOT NULL)"
    )
    conn.executemany("INSERT INTO invoice VALUES (?, ?, ?, ?)", ROWS)
    conn.commit()
    content = conn.serialize()
    conn.close()
    return content


@dataclass(frozen=True)
class World:
    cr: CrRow
    connection_id: uuid.UUID


async def _cr(project_id: uuid.UUID, org_id: uuid.UUID) -> CrRow:
    async with session_scope() as session:
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org_id,
            project_id=project_id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals, net of customer credits.",
            status="in_business_review",
            idempotency_key=None,
        )
        cr = await crs.update_cr(session, cr.id, fingerprint=FP)
        question = NewQuestion(
            seq=2,
            key="comp.credit_basis",
            scope={},
            text="Which amount does the rate apply to?",
            detector="vague",
            why="It changes the payout.",
            blocking=False,
            options=OPTIONS,  # pyright: ignore[reportArgumentType] - JSON
            department_id=None,
            routed_to=[],
            routing_reason="the comp owner's",
            status="asked",
        )
        await questions.add_question(session, org_id, cr.id, question)
    return cr


@pytest.fixture
async def world(
    engine_on: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    registry = Registry.load(["database"], {}, guard=Guard((), ()))
    async with new_session() as s:
        org, _ = await profile.put_org(s, slug="k", name="Kestrel")
        project = await profile.create_project(s, name="Comp")
        form = credentials.Form(
            {"engine": "sqlite"}, {}, credentials.Upload("erp.db", _file())
        )
        row = await credentials.connect(s, registry, project, "database", form, by="a")
        row = await service.refresh(s, registry, row)
        scope = IntegrationScope(resources=[INV])
        after = await connections.put_scope(
            s, project.id, row.id, scope=scope, enabled=True
        )
        assert after is not None
        await sync_queue.scope_changed(s, row, after)
        await s.commit()
    sync.configure(
        registry, redis_url="redis://unused", index_slots=1,
        plan_embeddings=False,
    )  # fmt: skip
    await sync.sync_resource(
        project_id=str(project.id), connection_id=str(row.id), ref=INV
    )
    explore_map.configure(registry)
    monkeypatch.setitem(
        prototype._state,  # pyright: ignore[reportPrivateUsage] - the worker's boot
        "env",
        prototype._Env(FakeSandbox(), embeddings=False),  # pyright: ignore[reportPrivateUsage, reportArgumentType]
    )

    async def code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [SYSTEM], [SYSTEM.ref.label]

    monkeypatch.setattr(inputs, "_code", code)
    try:
        yield World(await _cr(project.id, org.id), row.id)
    finally:
        await registry.aclose()


def _mapped_frame() -> str:
    def col(column: str) -> dict[str, str]:
        return {"table": INV, "column": column}

    query = {
        "table_map": {
            "amount_cents": col("net_total"),
            "credits_cents": col("credits"),
        },
        "filters": {
            "S2": [{"column": col("credits"), "op": "gt", "value": "0"}],
            "S3": [{"column": col("status"), "op": "eq", "value": "paid"}],
        },
    }

    return json.dumps(frame_dict(record_query=query))


async def test_a_mapped_frame_runs_on_rows_no_model_ever_sees(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = {
        "workhorse": [_mapped_frame(), *(logic(TO_BE).model_dump_json(),) * 2],
        "crosscheck": [logic(TO_BE).model_dump_json()],
    }
    sent: list[str] = []
    with scripted_by_alias(monkeypatch, replies):
        scripted = llm.acompletion

        async def spy(alias: str, **kwargs: Any) -> Any:
            sent.extend(str(m.get("content")) for m in kwargs.get("messages", []))
            return await scripted(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
    assert row is not None, "the simulation didn't finish ok"
    source = f"connection:{world.connection_id}"
    assert row.record_source == source
    shown = {s.id: s for s in sim_view.simulation_out(row).scenarios}
    assert {(s.provenance, s.source_label) for s in shown.values()} == {
        (source, "Database · erp.db")
    }
    assert shown["S1"].record == {
        "id": "row:S1",
        "amount_cents": 432109,
        "credits_cents": 0,
    }
    assert shown["S2"].record == {
        "id": "row:S2",
        "amount_cents": 156725,
        "credits_cents": 25075,
    }
    assert len(sent) >= 4  # the frame and the three runs
    assert any("<tables>" in text and "net_total" in text for text in sent)
    for value in SEEN_ONLY_IN_ROWS:
        assert all(value not in text for text in sent), value


async def test_keeping_a_read_row_is_refused_and_typed_values_are_not(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = {
        "workhorse": [_mapped_frame(), *(logic(TO_BE).model_dump_json(),) * 2],
        "crosscheck": [logic(TO_BE).model_dump_json()],
    }
    with scripted_by_alias(monkeypatch, replies):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
    assert row is not None
    copied: Record = {"id": "row:S1", "amount_cents": 432109, "credits_cents": 0}
    with pytest.raises(Refused) as refused:  # "Edit a copy", sent unchanged
        keep.check_not_read(row, copied)
    assert (refused.value.status, refused.value.detail) == (422, keep.READ_ROW)
    async with new_session() as session:  # through Keep itself
        with pytest.raises(Refused, match="connected database"):
            await keep.keep(
                session, world.cr, world.cr.owner_id, record=copied, kind="normal",
                title="Mine", simulation_id=row.id,
            )  # fmt: skip
    keep.check_not_read(row, copied | {"amount_cents": 432110})  # typed: the person's
