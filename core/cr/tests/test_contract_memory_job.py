"""ADR 0015 §3 to §6 end to end on the scratch Postgres, the test Redis and the real
sandbox, the model scripted per alias: CR-A's simulation is built into a contract and
closed; a follow-up CR-B on the same function then simulates with A's signed scenarios
as inherited cases (no model sees them), stores its snapshot, builds a contract that
inherits A's system and, at its close, replaces it: A's conformance reads ``replaced``
and the stale check names a contract that closed after a snapshot."""

import os
from collections.abc import AsyncIterator

import pytest

from core import llm, queue
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import GROSS_TO_BE, SYSTEM, TO_BE, frame, logic
from core.agents.testing import scripted_by_alias
from core.cr import contract, coverage, keep, lineage, prototype, sim_view
from core.cr.answers import Refused
from core.cr.bundle import Bundle, load
from core.cr.contract_schemas import Behaviour, StoredConformance
from core.cr.prototype import inputs
from core.db import new_session, session_scope
from core.db.cr_rows import ContractRow, CrRow, NewQuestion, SimulationRow
from core.db.repos import contracts, crs, profile, questions, simulations
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose"]  # fixtures
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("k3"),  # k = 3, as written
]
FP = "f" * 64
TEXT = "Pay 8% commission on closed deals, net of customer credits."
QUESTION = NewQuestion(
    seq=2,
    key="comp.credit_basis",
    scope={},
    text="Which amount does the rate apply to?",
    detector="vague",
    why="It changes the payout.",
    blocking=False,
    options=[
        {"id": "net", "text": "Net of credits"},
        {"id": "gross", "text": "Gross amount"},
    ],
    department_id=None,
    routed_to=[],
    routing_reason="the comp owner's",
    status="asked",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _crs() -> tuple[CrRow, CrRow]:
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        made: list[CrRow] = []
        for _ in range(2):
            cr = await crs.create_cr(
                session,
                org_id=org.id,
                project_id=project.id,
                owner_id=owner.id,
                title="Pay 8%",
                text=TEXT,
                status="in_business_review",
                idempotency_key=None,
            )
            made.append(await crs.update_cr(session, cr.id, fingerprint=FP))
            await questions.add_question(session, org.id, cr.id, QUESTION)
    return made[0], made[1]


@pytest.fixture
async def pair(
    engine_on: None, box: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[CrRow, CrRow]]:
    del engine_on
    prototype.configure(box[1], runs_code=True, embeddings=False)

    async def code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [SYSTEM], [SYSTEM.ref.label]

    monkeypatch.setattr(inputs, "_code", code)
    await queue.connect(os.environ["REDIS_URL"])
    yield await _crs()
    await queue.disconnect()


def replies(code: str) -> dict[str, list[str]]:
    shown = logic(code).model_dump_json()
    return {
        "workhorse": [frame().model_dump_json(), shown, shown],
        "crosscheck": [shown],
    }


async def _simulate(cr: CrRow, code: str, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    with scripted_by_alias(monkeypatch, replies(code)):
        inner = llm.acompletion

        async def spy(alias: str, **kwargs: object) -> object:
            seen.append(str(kwargs.get("messages")))
            return await inner(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        await prototype.simulate(cr_id=cr.id, fingerprint=FP)
    return seen


async def _close(cr: CrRow) -> ContractRow:
    async with session_scope() as session:
        sim = await simulations.latest(session, cr.id, FP, ok_only=True)
        assert sim is not None
        built = await contract.build(session, cr, sim)
        signed = await contract.finalize(session, cr, built)
    assert signed is not None
    return signed


def _frozen(row: ContractRow) -> None:
    """The units and case titles the Contract page reads, frozen at build."""
    units = Behaviour.model_validate(row.behaviour).outputs
    assert units is not None
    assert [(u.name, u.unit) for u in units] == [("commission_cents", "USD cents")]
    cases = coverage.stored(row.inherits)[0].scenarios
    titles = {c.signed_id: c.title for c in cases}
    assert titles == {
        "S1": "A deal with no credits",
        "S2": "A deal with credits",
        "S3": "No credits to net",  # kept since 0.6.1's check 5: its figures change
    }


async def _keep_refuses(child: CrRow, row: SimulationRow) -> None:
    """Keep never takes a signed case as an example (ADR 0015 §4)."""
    framed = Frame.model_validate(row.frame)
    copied = next(r for r in framed.records if r["id"] == "I-02")
    async with new_session() as session:
        with pytest.raises(Refused, match="signed contract"):
            await keep.keep(
                session, child, child.owner_id, record=dict(copied), kind="normal",
                title="Mine", simulation_id=row.id,
            )  # fmt: skip


async def test_a_follow_up_inherits_runs_and_replaces_its_parents_system(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    parent, child = pair
    await _simulate(parent, TO_BE, monkeypatch)
    signed = await _close(parent)
    assert SYSTEM.ref.id in {s.id for s in coverage.changed_systems(signed)}
    async with session_scope() as session:
        child = await crs.update_cr(
            session, child.id, follows_id=parent.id, follows_version=signed.version
        )
    seen = await _simulate(child, GROSS_TO_BE, monkeypatch)
    async with session_scope() as session:
        row = await simulations.latest(session, child.id, FP, ok_only=True)
        closed = await contracts.closed(session, child.project_id)
    assert row is not None
    assert [(c.cr_id, c.title) for c in closed] == [(parent.id, "Pay 8%")]
    (entry,) = coverage.stored(row.baselines)
    assert (entry.cr, entry.version, entry.system) == (parent.id, 1, SYSTEM.ref.id)
    assert entry.title == "Pay 8%"
    assert entry.refs  # the cited function both read
    results = {c.signed_id: c.result for c in entry.scenarios}
    # gross pays more on credits; S3 is kept since 0.6.1's check 5 (its rate moves)
    assert results == {"S1": "same", "S2": "changed", "S3": "same"}
    assert row.frame is not None
    signed_records = {str(r["id"]) for r in Frame.model_validate(row.frame).records}
    assert {"I-01", "I-02"} <= signed_records
    assert not any("I-01" in p for p in seen)  # no prompt holds an inherited case
    shown = sim_view.simulation_out(row)
    by = {s.id: s for s in shown.scenarios}
    assert by["I-02"].by == "inherited"
    assert by["I-02"].provenance == f"contract:{parent.id}:v1"
    assert by["I-02"].inherited is not None
    assert by["I-02"].inherited.result == "changed"

    await _keep_refuses(child, row)
    replacing = await _close(child)
    _frozen(replacing)
    (inherits,) = coverage.stored(replacing.inherits)
    assert (inherits.cr, inherits.system) == (parent.id, SYSTEM.ref.id)
    async with session_scope() as session:
        found = coverage.replaced_by(
            await contracts.closed(session, parent.project_id), parent.id, 1
        )
        assert [(s, r.cr) for s, r in found.items()] == [(SYSTEM.ref.id, child.id)]
        fresh = await crs.get_cr(session, parent.id)
        assert fresh is not None
        rechecked = await contract.run_checks(session, fresh, signed)
        bundle = await load(session, fresh)
    cells = StoredConformance.model_validate(rechecked.conformance).cells
    mine = [c for c in cells if c.system == SYSTEM.ref.id]
    assert mine
    assert {(c.status, c.reason) for c in mine} == {("not_run", "replaced")}
    out = lineage.replaced(bundle)
    assert out is not None
    assert out.whole
    assert [(s.system, s.cr) for s in out.systems] == [(SYSTEM.ref.id, child.id)]
    (event,) = coverage.replacements(replacing)
    assert event.data["changed"] is True


async def test_a_contract_closing_after_the_snapshot_makes_it_stale(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = pair
    await _simulate(first, TO_BE, monkeypatch)
    await _simulate(second, TO_BE, monkeypatch)  # nothing closed yet: no baselines
    await _close(first)
    async with session_scope() as session:
        cr = await crs.get_cr(session, second.id)
        assert cr is not None
        bundle = await load(session, cr)
    stale = coverage.stale(bundle, bundle.simulation)
    assert [(b.cr, b.system) for b in stale] == [(first.id, SYSTEM.ref.id)]
    assert coverage.stale_text(stale) == (
        f"{first.id} was approved since you simulated; Run again to include its cases"
    )
    await _simulate(second, TO_BE, monkeypatch)  # Run again takes the new snapshot
    async with session_scope() as session:
        bundle = await load(session, cr)
    assert coverage.stale(bundle, bundle.simulation) == []
    assert lineage.overlaps(bundle) == 1
