"""ADR 0015 QA without a database: fingerprints ignore the overlap; the lineage two
replacements deep; the 20-case cap across versions, newest first; ``explained_by``
naming a new decision by its label and never an unchanged param; the parent's signers
(two changed cases, a department the org dropped, a parent approved alone); and an
older version opened from history never reading ``replaced``."""

import uuid
from datetime import timedelta
from typing import Any, cast

import pytest

from core import llm
from core.agents.protolab.inputs import DecisionIn
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame_dict
from core.agents.testing import scripted_by_alias
from core.cr import coverage, signoff
from core.cr.contract_build import contract_risk
from core.cr.contract_view import contract_out
from core.cr.coverage import Baseline, InheritedCase
from core.cr.loop import current_fingerprint
from core.cr.prototype import inherited
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.prototype.store import basis_of
from core.cr.records import Gathered
from core.cr.tests import fixture
from core.cr.tests.simulation_factory import (
    AT,
    closed_of,
    new_contract,
    simulation_row,
)
from core.cr.tests.test_coverage import ERP, PLAN, REF, base, closed, own, system
from core.cr.tests.test_inherited import SECRET, baseline_sim, source
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies, simulate
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db.cr_rows import ContractRow

FINANCE = fixture.DEPTS["Finance"].id


def test_fingerprints_ignore_the_overlap_byte_for_byte() -> None:
    alone = fixture.bundle()
    held = [base("CR-1050").model_dump(mode="json")]
    overlapping = fixture.bundle(
        closed=[closed("CR-1050", days=-3), closed("CR-1061", days=-1)],
        simulation=simulation_row(baselines=held),
        newest=simulation_row(baselines=held),
    )
    assert current_fingerprint(overlapping) == current_fingerprint(alone)
    assert basis_of(overlapping) == basis_of(alone)


def test_the_lineage_two_replacements_deep() -> None:
    """CR-1042 v1 (ERP and the plan) → CR-1061 replaces its ERP → CR-1066 (following
    CR-1061) replaces CR-1061's ERP. A new follow-up of CR-1042 inherits ERP from
    CR-1066 and the plan from CR-1042, never CR-1042's or CR-1061's ERP."""
    parent = closed("CR-1042", systems=[system(), system(PLAN, refs=())])
    first = closed("CR-1061", days=2, follows="CR-1042", inherits=[base("CR-1042")])
    second = closed("CR-1066", days=4, follows="CR-1061", inherits=[base("CR-1061")])
    me = own(id="CR-1070", follows_id="CR-1042", follows_version=1)
    found = coverage.baselines(me, {}, [parent, first, second])
    assert [b.key for b in found] == [("CR-1066", 1, ERP), ("CR-1042", 1, PLAN)]
    # shared refs agree: only the newest in force on ERP, plus the parent's plan
    shared = coverage.baselines(me, {ERP: [REF]}, [parent, first, second])
    assert [b.key for b in shared] == [("CR-1066", 1, ERP), ("CR-1042", 1, PLAN)]


def _many(cr: str, n: int) -> inherited.Source:
    records = [{"id": f"R{i}", "amount_cents": i, "credits_cents": 0} for i in range(n)]
    scenarios: list[dict[str, Any]] = [
        {"id": f"S{i}", "kind": "normal", "title": f"{cr} {i}", "record_id": f"R{i}",
         "exercises": []} for i in range(n)
    ]  # fmt: skip
    outs: list[tuple[str, dict[str, Any]]] = [
        (f"S{i}", {"commission_cents": i}) for i in range(n)
    ]
    got = source(outs, baseline_sim(records, scenarios))
    row = got.contract.model_copy(update={"cr_id": cr})
    found = [b.model_copy(update={"cr": cr}) for b in got.baselines]
    return inherited.Source(found, row, got.frame, got.records)


def test_the_cap_is_twenty_across_versions_newest_first() -> None:
    framed = Gathered(Frame.model_validate(frame_dict()), [], ["generated"])
    got, (newer, older) = inherited.join(
        framed, [_many("CR-1050", 15), _many("CR-1042", 15)], ()
    )
    assert len(newer.scenarios) == 15
    assert newer.left_out == []
    assert len(older.scenarios) == 5
    assert [x.reason for x in older.left_out] == ["cap"] * 10
    ids = [s.id for s in got.frame.scenarios if s.id.startswith("I-")]
    assert ids == [f"I-{n:02d}" for n in range(1, 21)]
    sources = {r.id: r.source for r in got.records}
    assert sources["I-15"] == "contract:CR-1050:v2"
    assert sources["I-16"] == "contract:CR-1042:v2"


def test_explained_by_names_a_new_decision_by_label_never_an_unchanged_param() -> None:
    params = frame_dict()["params"]
    params[2] = {"name": "credit_basis", "value": "net", "source": {"decision": "D3"}}
    framed = Gathered(Frame.model_validate(frame_dict(params=params)), [], ["x"])
    d3 = DecisionIn(label="D3", key="comp.credit_basis", question="Net?", value="net")
    _, (entry,) = inherited.join(framed, [source()], [d3])
    assert entry.explains["credit_basis"] == "D3"  # a key the baseline didn't capture
    signed = source()
    same_params = [
        {"name": "rate", "value": 0.08, "source": {"request": "8%"}},
        {"name": "current_rate", "value": 0.06, "source": {"request": "6%"}},
        {"name": "credit_basis", "value": "net", "source": {"request": "net"}},
    ]
    captured: list[dict[str, Any]] = [
        {"id": "D-1", "label": "D1", "key": "comp.credit_basis", "question": "Net?",
         "value": "net", "decided_by": None, "decided_at": AT.isoformat(),
         "status": "confirmed", "reused_from": None, "sources": [],
         "exercised_by": []}
    ]  # fmt: skip
    row = signed.contract.model_copy(
        update={"params": same_params, "decisions": captured}
    )
    again = inherited.Source(signed.baselines, row, signed.frame, signed.records)
    _, (entry,) = inherited.join(framed, [again], [d3])
    assert entry.explains == {}  # every param as the baseline signed it


def _row(cr: str, version: int, status: str, **changes: object) -> ContractRow:
    new = new_contract("SIM-0001")
    return ContractRow(
        **new.model_dump(),
        cr_id=cr, version=version, org_id=uuid.uuid4(), status=status,
        conformance=None, conformance_at=None, created_at=AT,
        signed_at=AT if status == "signed" else None,
    ).model_copy(update=changes)  # fmt: skip


def _case(n: int, was: str, result: str) -> InheritedCase:
    return InheritedCase.model_validate(
        {"id": f"I-0{n}", "signed_id": was, "expected": {}, "result": result}
    )


def _inherit(*cases: InheritedCase, alone: bool = False) -> Baseline:
    return Baseline(
        cr="CR-1042", version=2, system="code", label="Commission code",
        title="Pay 8%", refs=[], closed_at=AT, scenarios=list(cases),
        approved_alone=alone,
    )  # fmt: skip


def test_the_parents_signers_with_why_and_who_lapses() -> None:
    kenji = fixture.KENJI.id
    dropped = uuid.uuid4()  # a department the org no longer has
    parent = _row(
        "CR-1042", 2, "signed", signer_people=[kenji], signer_departments=[dropped]
    )
    held = _inherit(_case(1, "S3", "changed"), _case(2, "S1", "same"))
    held = held.model_copy(
        update={"scenarios": [*held.scenarios, _case(3, "S5", "changed")]}
    )
    cr = fixture.CR.model_copy(
        update={"id": "CR-1061", "follows_id": "CR-1042", "follows_version": 2}
    )
    found = fixture.bundle(cr=cr, closed=[closed_of(parent)])
    joined = signoff.signer_set(found, contract_risk(found, 1), [held])
    assert kenji in joined.people
    assert dropped not in joined.departments
    row = _row(
        "CR-1061", 1, "in_sign_off", signer_people=[kenji],
        inherits=[held.model_dump(mode="json")], fingerprint=cr.fingerprint,
    )  # fmt: skip
    sim = simulation_row("CR-1061", baselines=[held.model_dump(mode="json")])
    out = contract_out(
        sim, [row], fixture.bundle(cr=cr, contract=row, closed=found.closed)
    )
    (signer,) = out.signers
    assert (
        signer.reason == "Signed CR-1042's contract v2, which changes on I-01 and I-03"
    )
    assert [(c.id, c.was) for c in signer.changed] == [("I-01", "S3"), ("I-03", "S5")]


def test_a_parent_approved_alone_brings_nobody_and_says_so() -> None:
    parent = _row("CR-1042", 2, "signed", approved_alone=True)
    held = _inherit(_case(1, "S3", "changed"), alone=True)
    cr = fixture.CR.model_copy(
        update={"id": "CR-1061", "follows_id": "CR-1042", "follows_version": 2}
    )
    found = fixture.bundle(cr=cr, closed=[closed_of(parent)])
    risk = contract_risk(found, 1)
    assert signoff.signer_set(found, risk, [held]) == signoff.signer_set(found, risk)
    row = _row("CR-1061", 1, "in_sign_off", inherits=[held.model_dump(mode="json")])
    sim = simulation_row("CR-1061", baselines=[held.model_dump(mode="json")])
    out = contract_out(
        sim, [row], fixture.bundle(cr=cr, contract=row, closed=found.closed)
    )
    (inherits,) = out.inherits
    assert inherits.approved_alone
    assert all(s.reason is None for s in out.signers)


def test_an_older_version_opened_from_history_never_reads_replaced() -> None:
    v1 = _row("CR-1042", 1, "signed")
    v2 = _row("CR-1042", 2, "signed", signed_at=AT + timedelta(hours=1))
    later = _row(
        "CR-1061", 1, "signed", signed_at=AT + timedelta(days=1),
        inherits=[_inherit(_case(1, "S1", "same")).model_dump(mode="json")],
    )  # fmt: skip
    closed_rows = [closed_of(r) for r in (v1, v2, later)]
    cr = fixture.CR.model_copy(update={"status": "approved_for_dev"})
    old = contract_out(
        simulation_row(),
        [v1, v2],
        fixture.bundle(cr=cr, contract=v1, closed=closed_rows),
    )
    assert old.replaced_by == []
    assert old.conformance is not None
    assert all(c.reason != "replaced" for c in old.conformance.cells)
    new = contract_out(
        simulation_row(),
        [v1, v2],
        fixture.bundle(cr=cr, contract=v2, closed=closed_rows),
    )
    assert [(r.system, r.cr) for r in new.replaced_by] == [("code", "CR-1061")]
    assert coverage.wholly(v2, ["code"]) is False  # v2 changed the plan too


SIGNED_FIGURE = str(round(SECRET * 0.08))
"""S1's signed output: an inherited case's expected figure never reaches a prompt."""


def _spy(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    inner = llm.acompletion

    async def spy(alias: str, **kwargs: Any) -> Any:
        seen.append(str(kwargs.get("messages")))
        return await inner(alias, **kwargs)

    monkeypatch.setattr(llm, "acompletion", spy)
    return seen


def _leaks(seen: list[str]) -> list[str]:
    """What of an inherited case any prompt holds: its IDs, records or figures."""
    marks = ("I-01", "I-02", str(SECRET), SIGNED_FIGURE, "contract:CR-1042", "DL-9")
    return [m for m in marks for p in seen if m in p]


@pytest.mark.anyio
@pytest.mark.usefixtures("k3")
async def test_no_inherited_record_or_figure_reaches_any_prompt_k3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Read(INPUTS, ["acme/comp"], inherited=(source(),))
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        seen = _spy(monkeypatch)
        done = await simulate(read, FakeSandbox())
    assert done.outcome == "ok", done.error_kind
    assert len(seen) == 4  # the Frame and three Logic calls
    assert _leaks(seen) == []
    assert {"I-01", "I-02"} <= {c.scenario for c in done.matrix.cells}


@pytest.mark.anyio
async def test_no_inherited_record_or_figure_reaches_any_prompt_two_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Read(INPUTS, ["acme/comp"], inherited=(source(),))
    with scripted(monkeypatch, two_replies()) as called:
        seen = _spy(monkeypatch)
        done = await simulate_inputs(
            read, cast("Any", FakeSandbox()), "t" * 32, two=True
        )
    assert done.outcome == "ok", done.error_kind
    assert {k for _, k in called} >= {"frame", "logic", "cases", "evaluate"}
    assert _leaks(seen) == []
