"""Act 6's risky seams (ADR 0012 §6), no database, sandbox or model: the sync wait on
a fake clock (busy then done, busy past the limit, the resource gone), the as-is
records once a proposed field exists, the code index's lookup by ref, and a connected
database's rows kept out of the Logic prompt."""

import contextlib
import uuid
from collections.abc import AsyncGenerator, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from core import codetext
from core.agents.protolab import agent
from core.agents.protolab.schemas import Frame, Logic, RecordField, Scenario
from core.agents.protolab.structure import Proposed, ProposedLineItem, ProposedPlanning
from core.agents.protolab.tests.world import INPUTS, SYSTEM, frame, logic_dict
from core.agents.testing import scripted_by_alias
from core.cr import rederive_checks, rederive_read
from core.cr.prototype import derive, execute
from core.cr.prototype.runs import lint
from core.db.cr_rows import RunResult
from core.db.rows import ConnectionRow, PlanItemRow, RepoSync
from core.tests.conftest import ast_nodes

pytestmark = pytest.mark.anyio
ROW = uuid.uuid4()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@contextlib.asynccontextmanager
async def _no_session() -> AsyncGenerator[object]:
    yield object()


def _state(status: str | None) -> RepoSync | None:
    if status is None:
        return None
    return RepoSync(
        connection_id=ROW, plugin_id="toy", enabled=True, health="ok",
        ref="acme/comp", status=status, sha="b" * 40 if status == "ok" else None,
        error=None, finished_at=None,
    )  # fmt: skip


async def _wait(
    monkeypatch: pytest.MonkeyPatch, states: Sequence[str | None], wait_s: float
) -> tuple[RepoSync | None, list[str]]:
    clock = [0.0]
    left = list(states)
    asked: list[str] = []

    async def tick(seconds: float) -> None:
        clock[0] += seconds

    async def sync(_: object, __: object, refs: Sequence[str], **___: object) -> None:
        asked.extend(refs)

    async def state(_: object, __: str) -> RepoSync | None:
        return _state(left.pop(0) if len(left) > 1 else left[0])

    monkeypatch.setattr(rederive_read, "_clock", lambda: clock[0])
    monkeypatch.setattr(rederive_read, "_sleep", tick)
    monkeypatch.setattr(rederive_read, "WAIT_S", wait_s)
    monkeypatch.setattr(rederive_read, "session_scope", _no_session)
    monkeypatch.setattr(rederive_read.sync_queue, "enqueue_syncs", sync)
    monkeypatch.setattr(rederive_read, "_state", state)
    row = cast("ConnectionRow", object())
    return await rederive_read.synced(row, "acme/comp", {}), asked


async def test_the_sync_wait_ends_done_late_or_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done, asked = await _wait(monkeypatch, ["queued", "running", "ok"], 60)
    assert done is not None
    assert (done.sha, asked) == ("b" * 40, ["acme/comp"])
    late, _ = await _wait(monkeypatch, ["running"], 10)
    assert late is None
    gone, _ = await _wait(monkeypatch, [None], 10)
    assert gone is None
    failed, _ = await _wait(monkeypatch, ["queued", "failed"], 60)
    assert failed is None


ITEM = ProposedLineItem(
    module="Commission", name="Clawback", format="boolean", why="Flags a late credit"
)


def _proposed_frame():
    base = frame()
    fields = [
        *base.record_schema.fields,
        RecordField(name="clawback", type="bool", proposed=ITEM.id),
    ]
    scenarios = [
        s.model_copy(update={"sets": {"clawback": True}}) if s.id == "S2" else s
        for s in base.scenarios
    ]
    return base.model_copy(
        update={
            "record_schema": base.record_schema.model_copy(update={"fields": fields}),
            "proposed": Proposed(planning=ProposedPlanning(line_items=[ITEM])),
            "scenarios": scenarios,
        }
    )


def _calls(f: Frame) -> list[dict[str, object]]:
    as_is, _, _ = execute._calls(f, [])  # pyright: ignore[reportPrivateUsage]
    return [c["record"] for c in as_is]


def test_the_as_is_reads_a_scenarios_value_once_the_field_exists() -> None:
    waiting = _proposed_frame()
    assert all("clawback" not in r for r in _calls(waiting))  # proposed: hidden
    assert _calls(frame()) == _calls(waiting)  # unchanged with no field exposed
    exists = PlanItemRow(
        node_id=1, ref="m:Commission#Clawback", object="m", module="Commission",
        name="Clawback", format="BOOLEAN", applies_to=[], formula=None, notes=None,
    )  # fmt: skip
    settled, diffs = rederive_checks.settle_structure(waiting, [exists])
    assert diffs == {}
    by_scenario = dict(
        zip([s.id for s in settled.scenarios], _calls(settled), strict=True)
    )
    assert by_scenario["S2"]["clawback"] is True
    assert "clawback" not in by_scenario["S1"]  # no value set, none read


def test_the_code_index_looks_symbols_up_by_ref(tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    (tree / "comp").mkdir(parents=True)
    (tree / "comp" / "rates.py").write_text(
        "def net(a, b):\n    return a - b\n\n\ndef gross(a):\n    return a\n"
    )
    db = tmp_path / "text.db"
    codetext.build(tree, db, ast_nodes(tree))
    with contextlib.closing(codetext.TextIndex(db)) as ix:
        hits = ix.lookup(["comp/rates.py#net", "comp/rates.py#net", "comp/x.py#y"], 1)
        assert ix.lookup([], 10) == []
    assert [(h.ref, h.start_line, h.source) for h in hits] == [
        ("comp/rates.py#net", 1, "def net(a, b):")
    ]


async def test_rows_never_reach_the_logic_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = frame()
    records = [*(base.records or []), {"id": "row:7f3a", "amount_cents": 98_765_431}]
    scenarios = [
        *base.scenarios,
        Scenario(id="S9", kind="normal", title="A read row", record_id="row:7f3a",
                 exercises=[]),
    ]  # fmt: skip
    with_row = base.model_copy(update={"records": records, "scenarios": scenarios})
    sent: list[str] = []

    async def call(*args: object, **kwargs: object) -> derive.Called[Logic]:
        sent.append(str(args[2]))  # spec, prompt, message
        return derive.Called(None, datetime.now(UTC), RunResult(outcome="error"))

    monkeypatch.setattr(derive, "_call", call)
    await derive.logic(agent.LOGIC[0], INPUTS, with_row, SYSTEM, lint, trace="t")
    (message,) = sent
    assert "98765431" not in message
    assert "DL-3" in message  # generated records still go
    assert derive.without_rows(with_row).records == base.records


async def test_a_bad_to_be_never_refuses_an_as_is_that_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad = logic_dict(
        to_be="def run(record, params):\n    return {'outputs': {}, 'trace': 0.08}\n",
        change={"needed": True, "why": "Pay 8% on 4 deals", "decisions": ["D9"]},
        draft={"kind": "code", "target_ref": "nowhere", "text": "+ 0.08"},
    )
    reply = Logic.model_validate(bad).model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [reply]}) as called:
        got = await derive.logic(
            agent.LOGIC[0], INPUTS, frame(), SYSTEM, lint, trace="t", today_only=True
        )
    assert called == ["workhorse"]  # accepted on the first reply
    assert got.output is not None
    assert got.attempts == 1
    assert got.output.to_be == got.output.as_is
    assert (got.output.change, got.output.draft) == (derive.TODAY, None)
