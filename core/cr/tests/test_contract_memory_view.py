"""ADR 0015 §5, §6, §8 on the Contract page and Simulate, no database: a replaced
system's cells read ``replaced`` with who replaced it; a follow-up in sign-off shows
what it inherits, the parent's signers and why they sign, and, on a stale snapshot,
the card's text first in ``waiting_on``; Simulate names an inherited case's
provenance and result, and the cases left out."""

import uuid
from datetime import UTC, datetime, timedelta

from core.agents.protolab.schemas import Scalar, Scenario
from core.cr.contract_view import contract_out
from core.cr.coverage import Baseline, InheritedCase, LeftOut, Result
from core.cr.sim_view import simulation_out
from core.cr.tests import fixture
from core.cr.tests.simulation_factory import (
    closed_of,
    frame,
    new_contract,
    simulation_row,
)
from core.db.cr_rows import ContractRow

AT = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
FINANCE = fixture.DEPTS["Finance"].id


def _row(cr: str, version: int, status: str, **changes: object) -> ContractRow:
    new = new_contract("SIM-0001")
    return ContractRow(
        **new.model_dump(),
        cr_id=cr, version=version, org_id=uuid.uuid4(), status=status,
        conformance=None, conformance_at=None, created_at=AT,
        signed_at=AT if status == "signed" else None,
    ).model_copy(update=changes)  # fmt: skip


def _inherit(result: Result | None = "changed") -> Baseline:
    case = InheritedCase(
        id="I-01", signed_id="S1", title="Signed, no credits",
        expected={"commission_cents": 1}, result=result,
    )  # fmt: skip
    return Baseline(
        cr="CR-1042", version=2, system="code", label="Commission code",
        title="Pay 8%", refs=[], closed_at=AT, scenarios=[case], signed_by=[FINANCE],
        left_out=[LeftOut(signed_id="S9", reason="outputs_gone")],
    )  # fmt: skip


def test_a_replaced_system_reads_replaced_with_who_replaced_it() -> None:
    mine = _row("CR-1042", 2, "signed")
    later = _row(
        "CR-1061", 1, "signed",
        inherits=[_inherit().model_dump(mode="json")],
        signed_at=AT + timedelta(days=1),
    )  # fmt: skip
    cr = fixture.CR.model_copy(update={"id": "CR-1042", "status": "approved_for_dev"})
    closed = [closed_of(r, "t") for r in (mine, later)]
    found = fixture.bundle(cr=cr, contract=mine, closed=closed)
    out = contract_out(simulation_row(), [mine], found)
    assert [(r.system, r.cr, r.version) for r in out.replaced_by] == [
        ("code", "CR-1061", 1)
    ]
    assert out.conformance is not None
    code = {(c.status, c.reason) for c in out.conformance.cells if c.system == "code"}
    assert code == {("not_run", "replaced")}
    plan = {c.status for c in out.conformance.cells if c.system == "plan"}
    assert "fail" in plan  # the plan system isn't replaced: still checked
    assert out.stale_baselines == []  # its own version closed


def test_a_follow_up_in_sign_off_shows_its_parent_and_why_they_sign() -> None:
    kenji = fixture.KENJI.id  # the parent's tagged signer, not one of this CR's
    parent = _row("CR-1042", 2, "signed", signer_people=[kenji])
    row = _row(
        "CR-1061", 1, "in_sign_off",
        inherits=[_inherit().model_dump(mode="json")],
        signer_people=[kenji],
    )  # fmt: skip
    cr = fixture.CR.model_copy(
        update={
            "id": "CR-1061",
            "status": "awaiting_approvals",
            "fingerprint": row.fingerprint,
            "follows_id": "CR-1042",
            "follows_version": 2,
        }
    )
    found = fixture.bundle(cr=cr, contract=row, closed=[closed_of(parent)])
    held = [  # the snapshot holds the parent, on both its systems
        _inherit().model_copy(update={"system": s}).model_dump(mode="json")
        for s in ("code", "plan")
    ]
    out = contract_out(simulation_row("CR-1061", baselines=held), [row], found)
    (inherits,) = out.inherits
    assert (inherits.cr, inherits.version, inherits.label, inherits.title) == (
        "CR-1042", 2, "Commission code", "Pay 8%"
    )  # fmt: skip
    assert inherits.closed_at == AT
    assert [(s.signed_id, s.title, s.expected) for s in inherits.scenarios] == [
        ("S1", "Signed, no credits", {"commission_cents": 1})  # frozen with the case
    ]
    assert out.outputs is None  # a version built before units were frozen
    assert [(s.id, s.result) for s in inherits.scenarios] == [("I-01", "changed")]
    assert [(x.version, x.title, x.signed_id, x.reason) for x in inherits.left_out] == [
        (2, "Pay 8%", "S9", "outputs_gone")
    ]
    (signer,) = out.signers
    assert signer.reason == "Signed CR-1042's contract v2, which changes on I-01"
    assert [(c.id, c.was) for c in signer.changed] == [("I-01", "S1")]
    assert out.stale_baselines == []
    # a snapshot from before the parent closed is stale: the card, but no hold yet
    early = contract_out(simulation_row("CR-1061"), [row], found)
    assert [(b.cr, b.title) for b in early.stale_baselines] == [("CR-1042", "Pay 8%")]
    assert [w.label for w in early.waiting_on] == ["v1"]  # the hold joins later


def test_simulate_names_an_inherited_case_and_the_cases_left_out() -> None:
    record: dict[str, Scalar] = {"id": "I-01", "amount_cents": 1, "credits_cents": 0}
    row = simulation_row()
    signed = Scenario(
        id="I-01", kind="normal", title="Signed", record_id="I-01", exercises=[]
    )
    old = frame()
    frame_ = old.model_copy(
        update={
            "records": [*old.records, record],
            "scenarios": [*old.scenarios, signed],
        }
    ).model_dump(mode="json")
    stored = {"id": "I-01", "source": "contract:CR-1042:v2", "values": record}
    row = row.model_copy(
        update={
            "frame": frame_,
            "records": [*row.records, stored],
            "baselines": [_inherit().model_dump(mode="json")],
        }
    )
    out = simulation_out(row, departments={FINANCE: "Finance"})
    case = next(s for s in out.scenarios if s.id == "I-01")
    assert (case.by, case.provenance) == ("inherited", "contract:CR-1042:v2")
    assert case.inherited is not None
    assert (case.inherited.signed_id, case.inherited.result) == ("S1", "changed")
    assert [
        (x.cr, x.version, x.title, x.signed_id, x.reason)
        for x in out.inherited_left_out
    ] == [("CR-1042", 2, "Pay 8%", "S9", "outputs_gone")]
    (head,) = out.baselines
    assert (head.cr, head.version, head.title, head.system_label, head.signed_by) == (
        "CR-1042", 2, "Pay 8%", "Commission code", ["Finance"]
    )  # fmt: skip
    assert head.closed_at == AT
    assert all(s.inherited is None for s in out.scenarios if s.id != "I-01")
