"""A realistic ``simulation`` row and a contract built on it (ADR 0012 §3, §4), for
tests that need one before PROTOLAB runs: the CR loop's task 3b, the views, the API.

CR-1042's spine: 3 generated records, 2 systems (the commission code and the comp plan
model), k = 3 runs (two ``workhorse``, one ``crosscheck``). S1 and S2 agree on every
cell; S3 (a credit posted after the payout) splits: the code's runs disagree, the
plan's are 2 of 3. Money is integer cents. The outputs stand in for sandbox results.

    new_simulation(fingerprint)       -> NewSimulation, for ``simulations.create``
    simulation_row(cr_id, fingerprint) -> SimulationRow, in memory, for the views
    new_contract(simulation_id, fingerprint) -> NewContract, for ``create_version``
    signed_event(person_id, departments) -> NewEvent, a ``contract_signed`` for ``add_event``
"""

import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

from core.agents.protolab.schemas import (
    Assumed,
    Cell,
    Change,
    Code,
    Dissent,
    Draft,
    Execution,
    Frame,
    FromCite,
    FromRequest,
    Logic,
    Matrix,
    Outputs,
    OutputSpec,
    Param,
    RecordField,
    RecordSchema,
    Run,
    RunCell,
    RunLogic,
    Scenario,
    StoredRecord,
    SystemRef,
    Traces,
    agreement,
    code_hash,
)
from core.agents.protolab.structure import Guess
from core.cr import conformance, contract_drafts
from core.cr.contract_schemas import (
    Behaviour,
    DecisionCapture,
    ExcludedScenario,
    Outcome,
)
from core.db.cr_rows import (
    ClosedContract,
    ContractRow,
    NewContract,
    NewEvent,
    NewSimulation,
    SimulationRow,
)

AT = datetime(2026, 11, 15, 10, 31, tzinfo=UTC)
FINGERPRINT = "9f2c41e" + "0" * 57
MODELS = ("workhorse", "workhorse", "crosscheck")
SYSTEMS = (
    SystemRef(id="code", label="Commission code", kind="code", commit="a1b2c3d"),
    SystemRef(id="plan", label="Comp plan model", kind="planning", commit="rev-118"),
)
CITE = "erp/commission.py#compute"
PLAN_ITEM = "comp/Commission#commission"
AS_IS = (
    "def run(record, params):\n"
    "    pay = round(record['amount_cents'] * params['current_rate'])\n"
    "    return {'outputs': {'commission_cents': pay}, 'trace': ['gross']}\n"
)
TO_BE = (
    "def run(record, params):\n"
    "    basis = max(record['amount_cents'] - record['credits_cents'], 0)\n"
    "    return {'outputs': {'commission_cents': round(basis * params['rate'])},"
    " 'trace': ['net of credits']}\n"
)
TO_BE_BY_RUN = (  # three independent derivations, written a little differently
    TO_BE,
    TO_BE.replace("basis * params['rate']", "params['rate'] * basis"),
    TO_BE.replace("basis", "net"),
)
RECORDS = (
    {"id": "DL-4471", "amount_cents": 22_500_000, "credits_cents": 0},
    {"id": "DL-4502", "amount_cents": 5_000_000, "credits_cents": 5_000_000},
    {"id": "DL-4519", "amount_cents": 10_000_000, "credits_cents": 2_000_000},
)
AS_IS_CENTS = {"S1": 1_350_000, "S2": 300_000, "S3": 600_000}
TO_BE_CENTS = {  # scenario → system → each run's to-be output
    "S1": {"code": (1_800_000,) * 3, "plan": (1_800_000,) * 3},
    "S2": {"code": (0,) * 3, "plan": (0,) * 3},
    "S3": {"code": (640_000, 800_000, 0), "plan": (640_000, 640_000, 800_000)},
}


def frame() -> Frame:
    return Frame(
        record_schema=RecordSchema(
            entity="deal",
            fields=[
                RecordField(name="amount_cents", type="int", unit="USD cents"),
                RecordField(name="credits_cents", type="int", unit="USD cents"),
            ],
        ),
        outputs=[OutputSpec(name="commission_cents", type="int", unit="USD cents")],
        params=[
            Param(name="rate", value=0.08, source=FromRequest(request="8%")),
            Param(
                name="current_rate", value=0.06, source=FromCite(cite=CITE, lines=[42])
            ),
            Param(
                name="credits_after_payout",
                value="reduce",
                source=Assumed(assumed=["reduce", "ignore"]),
            ),
        ],
        records=[dict(r) for r in RECORDS],
        scenarios=[
            Scenario(
                id="S1",
                kind="normal",
                title="A closed deal, no credits",
                record_id="DL-4471",
                exercises=["rate"],
            ),
            Scenario(
                id="S2",
                kind="boundary",
                title="Credits equal the deal",
                record_id="DL-4502",
                exercises=["rate"],
            ),
            Scenario(
                id="S3",
                kind="exception",
                title="A credit after the payout",
                record_id="DL-4519",
                exercises=["credits_after_payout"],
            ),
        ],
        statement="Pay 8% commission on closed deals, net of customer credits.",
        cites=[CITE],
    )


def _cents(value: int) -> Outputs:
    return {"commission_cents": value}


def _draft(system: str) -> Draft:
    if system == "code":
        return Draft(kind="code", target_ref=CITE, text="- gross\n+ net")
    return Draft(
        kind="planning_formula", target_ref=PLAN_ITEM, text="Commission = Amount * Rate"
    )


def _logic(system: str, to_be: str, *, drafted: bool) -> RunLogic:
    """``drafted``: the run wrote a draft that passed check 6 (PROTOLAB 0.3.0); without
    it, the system's draft was null or dropped (``draft_refused``)."""
    return RunLogic(
        logic=Logic(
            system=system,
            as_is=Code(code=AS_IS, cites=[]),
            to_be=Code(code=to_be, cites=[]),
            change=Change(
                needed=True, why="Commission is paid net of credits", decisions=["D1"]
            ),
            draft=_draft(system) if drafted else None,
        ),
        code_hash=code_hash({"as_is": AS_IS, "to_be": to_be}),
    )


def runs(*, drafted: bool = False) -> list[Run]:
    return [
        Run(
            model=model,
            ok=True,
            code_hash=code_hash(
                {s.id: {"as_is": AS_IS, "to_be": TO_BE_BY_RUN[k]} for s in SYSTEMS}
            ),
            logic=[_logic(s.id, TO_BE_BY_RUN[k], drafted=drafted) for s in SYSTEMS],
            cells=[
                RunCell(
                    scenario=scenario,
                    system=system,
                    as_is=Execution(outputs=_cents(AS_IS_CENTS[scenario])),
                    to_be=Execution(outputs=_cents(by_run[k])),
                )
                for scenario, systems in TO_BE_CENTS.items()
                for system, by_run in systems.items()
            ],
        )
        for k, model in enumerate(MODELS)
    ]


def _cell(scenario: str, system: str) -> Cell:
    """The canonical run (0) gives the outputs; the votes are the largest group."""
    by_run = TO_BE_CENTS[scenario][system]
    top, votes = Counter(by_run).most_common(1)[0]
    return Cell(
        scenario=scenario,
        system=system,
        agreement=agreement(votes),
        votes=votes,
        as_is=_cents(AS_IS_CENTS[scenario]),
        to_be=_cents(by_run[0]),
        trace=Traces(as_is=["gross"], to_be=["net of credits"]),
        dissent=[
            Dissent(run=k, as_is=_cents(AS_IS_CENTS[scenario]), to_be=_cents(v))
            for k, v in enumerate(by_run)
            if v != top
        ],
    )


def matrix() -> Matrix:
    return Matrix(
        systems=list(SYSTEMS),
        cells=[_cell(sc, sy) for sc, systems in TO_BE_CENTS.items() for sy in systems],
    )


def new_simulation(fingerprint: str = FINGERPRINT, **changes: object) -> NewSimulation:
    """An ``ok`` simulation; ``changes`` override any column (``outcome=None`` for one
    still running)."""
    values: dict[str, object] = {
        "fingerprint": fingerprint,
        "outcome": "ok",
        "ended_at": AT + timedelta(minutes=2),
        "frame": frame().model_dump(mode="json"),
        "records": [
            StoredRecord(
                id=str(r["id"]), source="generated", values=dict(r)
            ).model_dump(mode="json")
            for r in RECORDS
        ],
        "runs": [r.model_dump(mode="json") for r in runs()],
        "cells": matrix().model_dump(mode="json"),
        "canonical": 0,
        "guessed": [
            Guess(
                param="credits_after_payout", status="asked", question="D5"
            ).model_dump()
        ],
    }
    return NewSimulation.model_validate(values | changes)


def simulation_row(
    cr_id: str = "CR-1042", fingerprint: str = FINGERPRINT, **changes: object
) -> SimulationRow:
    new = new_simulation(fingerprint, **changes)
    return SimulationRow(
        **new.model_dump(),
        id="SIM-0001",
        org_id=uuid.uuid4(),
        cr_id=cr_id,
        started_at=AT,
    )


def new_contract(simulation_id: str, fingerprint: str = FINGERPRINT) -> NewContract:
    """Version 1's build: S3 is left out, as its code runs disagree."""
    behaviour = Behaviour(
        statement=frame().statement,
        outcomes=[
            Outcome(scenario="S1", outputs=_cents(1_800_000)),
            Outcome(scenario="S2", outputs=_cents(0)),
        ],
        excluded=[ExcludedScenario(scenario="S3", reason="The models disagree")],
    )
    decision = DecisionCapture(
        id="D-0143",
        label="D1",
        key="rules.credits_basis",
        question="Are credits netted?",
        value="net",
        decided_by=None,
        decided_at=AT,
        status="confirmed",
        reused_from=None,
        sources=[],
        exercised_by=[],
    )
    pinned = conformance.pinned(simulation_row())
    assert not isinstance(pinned, str)
    kept = behaviour.outcomes
    drafts = contract_drafts.drafts(pinned, kept)
    touched = contract_drafts.systems(pinned, drafts, kept)
    return NewContract(
        fingerprint=fingerprint,
        simulation_id=simulation_id,
        code_hash=runs()[0].code_hash,
        drafts=[d.model_dump(mode="json") for d in drafts],
        systems=[s.model_dump(mode="json") for s in touched],
        behaviour=behaviour.model_dump(mode="json"),
        params=[p.model_dump(mode="json") for p in frame().params],
        decisions=[decision.model_dump(mode="json")],
    )


def signed_event(
    person_id: uuid.UUID,
    departments: Sequence[uuid.UUID] = (),
    *,
    as_person: bool = False,
    via: Mapping[uuid.UUID, str] | None = None,
    version: int = 1,
    fingerprint: str = FINGERPRINT,
) -> NewEvent:
    """A signature as ``contract_sign.sign`` records it: ``data: {version, fingerprint,
    departments, as_person, via: {department: how}}``, each by sign-off unless ``via``
    says otherwise."""
    how = via if via is not None else dict.fromkeys(departments, "sign_off")
    return NewEvent(
        type="contract_signed",
        actor=f"person:{person_id}",
        reason=f"Signed v{version}",
        data={
            "version": version,
            "fingerprint": fingerprint,
            "departments": [str(d) for d in departments],
            "as_person": as_person,
            "via": {str(d): v for d, v in how.items()},
        },
    )


def closed_of(
    row: ContractRow, title: str = "Pay 8%", follows: str | None = None
) -> ClosedContract:
    """A signed version as ``contracts.closed`` reads it (ADR 0015 §3)."""
    mine = set(ClosedContract.model_fields) - {"title", "follows_id"}
    return ClosedContract(
        **row.model_dump(include=mine), title=title, follows_id=follows
    )
