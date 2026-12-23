"""ADR 0012 §3, §4, §9: the simulation row's JSON is typed, Simulate shows the cells
with their agreement and the agreed share, a run in progress shows its state, and the
contract names each system's commit and this version's signatures."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import JsonValue, ValidationError

from core.agents.protolab.schemas import Frame
from core.cr.contract_schemas import Behaviour, Rederivation, Rederiving
from core.cr.contract_view import contract_out, history
from core.cr.sim_view import simulation_out
from core.cr.tests import fixture
from core.cr.tests.simulation_factory import (
    FINGERPRINT,
    frame,
    new_contract,
    signed_event,
    simulation_row,
)
from core.db.cr_rows import ContractRow, EventRow, NewEvent

AT = datetime(2026, 11, 15, 11, 2, tzinfo=UTC)


FINANCE = fixture.DEPTS["Finance"].id
ENGINEERING = fixture.DEPTS["Engineering"].id


def test_simulate_shows_every_cell_its_agreement_and_provenance() -> None:
    out = simulation_out(simulation_row())
    assert (out.id, out.state, out.fingerprint) == ("SIM-0001", "ok", FINGERPRINT)
    marks = {(c.scenario, c.system): (c.agreement, c.votes) for c in out.cells}
    assert marks[("S1", "code")] == ("agreed", 3)
    assert marks[("S3", "code")] == ("disagree", 1)
    assert marks[("S3", "plan")] == ("majority", 2)
    assert out.agreement_share == pytest.approx(4 / 6)
    plan_s3 = next(c for c in out.cells if (c.scenario, c.system) == ("S3", "plan"))
    assert [(d.run, d.to_be) for d in plan_s3.dissent] == [
        (
            3,
            {"commission_cents": 800_000},
        )  # Run 3: the API's run references are 1-based
    ]
    assert {s.provenance for s in out.scenarios} == {"generated"}
    assert out.scenarios[0].record == {
        "id": "DL-4471",
        "amount_cents": 22_500_000,
        "credits_cents": 0,
    }
    assert [r.canonical for r in out.runs] == [True, False, False]
    assert [r.model for r in out.runs] == ["workhorse", "workhorse", "crosscheck"]
    assert {c.system for c in out.runs[0].code} == {"code", "plan"}
    assert out.asked == ["D5"]
    assert [s.id for s in out.systems] == ["code", "plan"]


def test_a_run_in_progress_has_no_frame_yet() -> None:
    row = simulation_row(
        outcome=None, ended_at=None, frame=None, records=[], runs=[], cells=None,
        canonical=None, guessed=[],
    )  # fmt: skip
    out = simulation_out(row)
    assert (out.state, out.at, out.statement) == ("running", row.started_at, None)
    assert (out.cells, out.scenarios, out.agreement_share) == ([], [], None)


def test_a_frame_always_gives_records_and_a_query_beside_them() -> None:
    given = frame().model_dump(mode="json")
    with pytest.raises(ValidationError, match="records"):
        Frame.model_validate(given | {"records": None})
    column: JsonValue = {"table": "deals", "column": "amount"}
    query: JsonValue = {"table_map": {"amount_cents": column}, "filters": {"S1": []}}
    assert Frame.model_validate(given | {"record_query": query})  # records: fallback
    stray: JsonValue = {"table_map": {}, "filters": {"S9": []}}
    with pytest.raises(ValidationError, match="S9"):
        Frame.model_validate(given | {"record_query": stray})
    with pytest.raises(ValidationError, match='text "id" field'):
        Frame.model_validate(given | {"records": [{"amount_cents": 1}]})
    with pytest.raises(ValidationError, match="DL-4519"):  # S3's record isn't given
        Frame.model_validate(given | {"records": given["records"][:2]})


def test_the_canonical_run_is_one_of_the_runs() -> None:
    with pytest.raises(ValidationError, match="canonical run 3"):
        simulation_row(canonical=3)
    with pytest.raises(ValidationError, match="canonical run 0"):
        simulation_row(runs=[])


def test_an_assumed_param_names_two_alternatives() -> None:
    given = frame().model_dump(mode="json")
    given["params"][2]["source"] = {"assumed": ["reduce"]}
    with pytest.raises(ValidationError):
        Frame.model_validate(given)


def _stored(event: NewEvent) -> EventRow:
    return EventRow(**event.model_dump(), id=1, cr_id="CR-1042", at=AT)


def _contract(version: int, status: str, **decisions: str) -> ContractRow:
    new = new_contract("SIM-0001", f"{version:064x}" if version > 2 else FINGERPRINT)
    captured: list[JsonValue] = [
        {"id": f"D-01{i}", "label": label, "key": f"rules.{label.lower()}",
         "question": "?", "value": value, "decided_by": None,
         "decided_at": AT.isoformat(), "status": "confirmed", "reused_from": None,
         "sources": [], "exercised_by": []}
        for i, (label, value) in enumerate(decisions.items())
    ]  # fmt: skip
    if captured:
        new = new.model_copy(update={"decisions": captured})
    return ContractRow(
        **new.model_dump(),
        cr_id="CR-1042", version=version, org_id=uuid.uuid4(), status=status,
        conformance=None, conformance_at=None, created_at=AT, signed_at=None,
    )  # fmt: skip


def test_the_contract_names_commits_and_this_versions_signatures() -> None:
    simulation = simulation_row()
    row = _contract(2, "in_sign_off").model_copy(
        update={"signer_departments": [FINANCE, ENGINEERING]}
    )
    lena, sofia = fixture.LENA.id, fixture.SOFIA.id
    events = [
        _stored(signed_event(lena, [FINANCE], version=2)),
        _stored(signed_event(lena, [ENGINEERING], version=1)),  # an earlier version's
        _stored(signed_event(lena, [ENGINEERING], version=2, fingerprint="1" * 64)),
        _stored(
            signed_event(lena, [ENGINEERING], version=2).model_copy(
                update={"actor": "agent:X"}
            )
        ),
        _stored(
            signed_event(sofia, [ENGINEERING], version=2).model_copy(
                update={"type": "behaviour_approved"}
            )
        ),
    ]
    awaiting = fixture.CR.model_copy(
        update={"status": "awaiting_approvals", "fingerprint": row.fingerprint}
    )
    found = fixture.bundle(cr=awaiting, contract=row, events=events)
    out = contract_out(simulation, [row], found)
    assert [s.source for s in out.systems] == ["code@a1b2c3d", "formulas@rev-118"]
    assert [(s.person_id, s.departments) for s in out.signatures] == [(lena, [FINANCE])]
    assert [(w.label, w.department and w.department.name) for w in out.waiting_on] == [
        ("v2", "Engineering")
    ]
    assert out.can_sign is None
    mine = contract_out(simulation, [row], found, caller=fixture.KENJI.id)
    assert mine.can_sign is not None
    assert [d.name for d in mine.can_sign.departments] == ["Engineering"]
    assert contract_out(simulation, [row], found, caller=lena).can_sign is None
    review = found.cr.model_copy(update={"status": "in_business_review"})
    moved = found.cr.model_copy(update={"fingerprint": "1" * 64})
    for cr in (review, moved):  # where sign would answer 409, Sign isn't offered
        elsewhere = fixture.bundle(cr=cr, contract=row, events=events)
        kenji = contract_out(simulation, [row], elsewhere, caller=fixture.KENJI.id)
        assert kenji.can_sign is None
    assert [o.scenario for o in out.outcomes] == ["S1", "S2"]
    assert [e.scenario for e in out.excluded] == ["S3"]
    assert [p.name for p in out.params] == [
        "rate",
        "current_rate",
        "credits_after_payout",
    ]
    assert out.decisions[0].label == "D1"
    assert out.conformance is not None  # computed on read until it's frozen
    assert out.conformance_at is None
    assert [(s.id, s.conformance.passed, s.conformance.fail) for s in out.systems] == [
        ("code", 0, 2),
        ("plan", 0, 2),
    ]


def test_history_names_the_decisions_each_version_changed() -> None:
    versions = [
        _contract(1, "superseded", D1="net", D2="close"),
        _contract(3, "superseded", D1="gross"),  # D2 left force
        _contract(4, "in_sign_off", D1="net", D2="close", D3="tagged"),
    ]
    shown = history(versions)
    assert [(v.version, v.status, v.changed, v.removed) for v in shown] == [
        (1, "superseded", [], []),
        (3, "superseded", ["D1"], ["D2"]),
        (4, "in_sign_off", ["D1", "D2", "D3"], []),
    ]
    assert shown[0].reason.model_dump() == {
        "added": [], "removed": [], "decisions": [], "by": None,
    }  # fmt: skip
    assert shown[1].reason.decisions == ["D1", "D2"]


def test_a_version_says_why_it_was_built_and_when_it_was_superseded() -> None:
    lena = uuid.uuid4()
    first = _contract(1, "superseded", D1="net")
    later = _contract(3, "in_sign_off", D1="gross")
    decisions = later.decisions[0]
    assert isinstance(decisions, dict)
    behaviour = Behaviour.model_validate(later.behaviour)
    later = later.model_copy(
        update={
            "decisions": [{**decisions, "decided_by": str(lena)}],
            "behaviour": behaviour.model_copy(
                update={"outcomes": behaviour.outcomes[:1]}
            ).model_dump(mode="json"),
        }
    )
    gone = _stored(
        NewEvent(type="contract_superseded", actor="agent:X", data={"version": 1})
    )
    shown = history([first, later], [gone], {lena: "Lena Brandt"})
    assert shown[0].superseded_at == gone.at
    assert shown[1].superseded_at is None
    why = shown[1].reason
    assert (why.added, why.removed, why.decisions) == ([], ["S2"], ["D1"])
    assert why.by is not None
    assert (why.by.id, why.by.display_name) == (lena, "Lena Brandt")


def test_a_kept_record_names_who_added_it() -> None:
    lena = uuid.uuid4()
    row = simulation_row()
    records = list(row.records)
    first = records[0]
    assert isinstance(first, dict)
    records[0] = {**first, "source": f"kept:{lena}"}
    out = simulation_out(row.model_copy(update={"records": records}), {lena: "Lena"})
    assert (out.scenarios[0].provenance, out.scenarios[0].added_by) == (
        f"kept:{lena}",
        "Lena",
    )
    assert out.scenarios[1].added_by is None


def test_each_department_counts_once_and_a_stray_signature_never() -> None:
    row = _contract(1, "in_sign_off").model_copy(
        update={"signer_departments": [FINANCE], "signer_people": [fixture.KENJI.id]}
    )
    lena, kenji = fixture.LENA.id, fixture.KENJI.id
    sales = fixture.DEPTS["Sales Ops"].id
    events = [
        _stored(signed_event(lena, [FINANCE])),
        _stored(signed_event(fixture.TOMAS.id, [FINANCE])),  # Finance again: one holds
        _stored(signed_event(fixture.AISHA.id, [sales])),  # not a signer department
        _stored(signed_event(lena, as_person=True)),  # not a tagged signer
        _stored(signed_event(kenji, as_person=True)),
        _stored(signed_event(kenji, as_person=True)),  # signed already
        _stored(signed_event(lena).model_copy(update={"data": {"version": 1}})),
        _stored(signed_event(lena).model_copy(update={"actor": "person:not-a-uuid"})),
    ]
    found = fixture.bundle(contract=row, events=events)
    out = contract_out(simulation_row(), [row], found)
    assert [(s.person_id, s.departments, s.as_person) for s in out.signatures] == [
        (lena, [FINANCE], False),
        (kenji, [], True),
    ]
    assert out.waiting_on == []


def test_act_6_shows_the_commit_it_read_and_what_it_is_re_deriving() -> None:
    simulation = simulation_row()
    signed = _contract(1, "signed")
    first = contract_out(simulation, [signed], fixture.bundle(contract=signed))
    assert first.conformance is not None
    stored = first.conformance.model_copy(
        update={
            "rederived": [
                Rederivation(system="code", commit="f1x", code_hashes=[], at=AT)
            ]
        }
    )
    row = _contract(1, "signed").model_copy(
        update={"conformance": stored.model_dump(mode="json", exclude={"rederiving"})}
    )
    reading = Rederiving(system="plan", commit="rev-119")
    out = contract_out(
        simulation, [row], fixture.bundle(contract=row), rederiving=[reading]
    )
    assert [s.source for s in out.systems] == ["code@f1x", "formulas@rev-118"]
    assert out.conformance is not None
    assert out.conformance.rederiving == [reading]
    assert [r.commit for r in out.conformance.rederived] == ["f1x"]
