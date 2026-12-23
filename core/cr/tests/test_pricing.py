"""ADR 0012 §8.7 on a CR with no examples, in memory: the sweep's consequences and the
unit-free rank, For you ordered by it, a stale figure hidden, the behaviour and the
business-review card from the simulation, the expense card only for money, and the
engine paths ignoring a kept record."""

from datetime import UTC, datetime
from typing import cast

import pytest
from pydantic import JsonValue

from core.agents.protolab.schemas import OutputSpec
from core.cr import expense, options, pricing, simulate, views
from core.cr.bundle import Bundle, as_person
from core.cr.for_you import ApproveBehaviourCard, QuestionCard
from core.cr.pricing import Swept
from core.cr.question_view import question_out
from core.cr.tests.fixture import (
    AISHA,
    CR,
    OPTIONS,
    ORG,
    SOFIA,
    bundle,
    event,
    question,
)
from core.cr.tests.simulation_factory import (
    FINGERPRINT,
    TO_BE_CENTS,
    frame,
    matrix,
    simulation_row,
)
from core.cr.tests.store import Store
from core.cr.tests.test_simulate import ROWS
from core.db import Session
from core.db.cr_rows import ExampleRow

AT = datetime(2026, 11, 15, 11, 0, tzinfo=UTC)
SIM = simulation_row()
GENERIC = CR.model_copy(update={"fingerprint": FINGERPRINT})


def sweep(label: str, by_option: dict[str, dict[str, int]]) -> list[Swept]:
    """Every run on every cell; ``by_option[option][scenario]`` replaces the to-be."""
    return [
        Swept(
            question=label,
            option=option,
            run=k,
            scenario=scenario,
            system=system,
            outputs={"commission_cents": changes.get(scenario, runs[k])},
        )
        for option, changes in by_option.items()
        for scenario, systems in TO_BE_CENTS.items()
        for system, runs in systems.items()
        for k in range(3)
    ]


# D1: only S3 moves (a third of the records); D2: S1 and S3 move by a quarter of S1.
D1 = sweep("D1", {"reduce": {}, "ignore": {"S3": 800_000}})
D2 = sweep("D2", {"8": {}, "10": {"S1": 2_250_000, "S3": 800_000}})


def priced(seq: int, swept: list[Swept]) -> list[JsonValue]:
    found = pricing.consequences(SIM, f"D{seq}", swept)
    assert found is not None
    out: list[JsonValue] = []
    for option, figures in found.items():
        stored: JsonValue = figures.model_dump(mode="json")
        out.append({"id": option, "text": option, "priced": stored})
    return out


def test_consequences_come_from_the_sweep_and_are_null_before_a_run() -> None:
    assert pricing.consequences(None, "D1", D1) is None
    running = simulation_row(outcome=None)
    assert pricing.consequences(running, "D1", D1) is None
    assert pricing.consequences(SIM, "D9", D1) is None  # nothing swept for it
    found = pricing.consequences(SIM, "D2", D2)
    assert found is not None
    ten = found["10"]
    assert (ten.figure, ten.unit, ten.spread) == (2_250_000, "USD cents", 0)
    assert ten.changed_share == 2 / 3
    assert ten.relative_spread == 450_000 / 1_800_000  # over the baseline's figure
    assert (ten.simulation_id, ten.fingerprint) == (SIM.id, FINGERPRINT)
    assert found["8"].changed_share == ten.changed_share  # one share per question


def test_the_sweep_is_capped_at_six_options() -> None:
    many = sweep("D1", {str(n): {"S1": n} for n in range(8)})
    found = pricing.consequences(SIM, "D1", many)
    assert found is not None
    assert list(found) == [str(n) for n in range(pricing.MAX_OPTIONS)]


def test_rank_and_a_stale_figure() -> None:
    d2 = priced(2, D2)
    assert pricing.rank(d2, FINGERPRINT) == (2 / 3, 0.25)
    assert pricing.rank(d2, "0" * 64) == (0.0, 0.0)  # an earlier version's
    assert pricing.rank([], FINGERPRINT) == (0.0, 0.0)  # before a run
    unpriced = question(1, "rules.x", None, "asked", options=[{"id": "a", "text": "a"}])
    shown = question_out(bundle(cr=GENERIC, questions=[unpriced]), unpriced, None)
    assert (shown.rank, shown.consequences_stale) == (0.0, False)


def test_the_relative_spread_is_clamped_for_ordering() -> None:
    far = sweep("D1", {"a": {}, "b": {"S1": 18_000_000}})  # ten times the baseline
    found = pricing.consequences(SIM, "D1", far)
    assert found is not None
    assert found["b"].relative_spread == 1.0


def _generic(**changes: object) -> Bundle:
    values: dict[str, object] = {
        "cr": GENERIC.model_copy(update={"status": "in_business_review"}),
        "questions": [],
        "examples": [],
        "simulation": SIM,
    }
    return bundle(**(values | changes))


def test_for_you_follows_the_rank_and_hides_a_stale_figure() -> None:
    to_aisha: dict[str, object] = {"routed_to": [AISHA.id], "blocking": False}
    low = question(1, "rules.credits", None, "asked", options=priced(1, D1), **to_aisha)
    high = question(2, "rules.rate", None, "asked", options=priced(2, D2), **to_aisha)
    plain = question(3, "crm.deal.amount", None, "asked", options=[], **to_aisha)
    found = _generic(questions=[low, high, plain])
    cards = views.for_you(found, AISHA.id).cards
    shown = [c.question for c in cards if isinstance(c, QuestionCard)]
    assert [q.label for q in shown] == ["D2", "D1", "D3"]  # rank, then seq
    assert [q.rank for q in shown] == [2 / 3, 1 / 3, 0.0]
    assert shown[0].consequence_unit == "USD cents"
    assert shown[0].options[1].priced is not None
    assert not shown[0].consequences_stale
    moved = found.cr.model_copy(update={"fingerprint": "1" * 64})
    stale = question_out(_generic(cr=moved, questions=[high]), high, AISHA.id)
    assert [o.priced for o in stale.options] == [None, None]
    assert (stale.rank, stale.consequence_unit, stale.consequences_stale) == (
        0.0,
        None,
        True,
    )
    before = [q.seq for q in views.waiting_on(bundle(), AISHA.id)]
    assert before == [2]  # a seeded CR, never simulated: as before


def test_the_behaviour_and_the_card_come_from_the_simulation() -> None:
    found = _generic()
    shown = simulate.simulated(found)
    assert shown is not None
    assert simulate.behaviour(found) is None  # no engine example
    assert simulate.approvable(found) == shown
    assert shown.statement == frame().statement
    assert [(o.scenario, o.outputs) for o in shown.outcomes] == [
        ("S1", {"commission_cents": 1_800_000}),
        ("S2", {"commission_cents": 0}),
    ]
    assert [(e.scenario, e.reason) for e in shown.excluded] == [
        ("S3", "The models disagree")
    ]
    card = next(
        c
        for c in views.for_you(found, SOFIA.id).cards
        if isinstance(c, ApproveBehaviourCard)
    )
    assert (card.example_id, card.simulation_id) == ("DL-4471", SIM.id)
    owner = views.for_you(_generic(simulation=None), SOFIA.id).cards
    assert not any(isinstance(c, ApproveBehaviourCard) for c in owner)
    assert simulate.simulated(_generic(simulation=None)) is None


def test_the_expense_card_shows_only_for_money_that_books_expense() -> None:
    found = expense.simulated(_generic(), AT)
    assert found is not None
    assert [(x.scenario, x.today_cents, x.behaviour_cents) for x in found.lines] == [
        ("S1", 1_350_000, 1_800_000)
    ]
    assert (found.delta_cents, found.simulation_id) == (450_000, SIM.id)
    no_expense = GENERIC.model_copy(update={"facts": {}})
    assert expense.simulated(_generic(cr=no_expense), AT) is None
    days = frame().model_dump(mode="json")
    days["outputs"] = [{"name": "commission_cents", "type": "int", "unit": "days"}]
    leave = simulation_row(frame=days)
    assert expense.simulated(_generic(simulation=leave), AT) is None
    assert expense.simulated(_generic(simulation=None), AT) is None


def test_the_engine_paths_skip_a_kept_record() -> None:
    kept = ExampleRow(
        id="kept:CR-1042:ab",
        project_id=ROWS[0].project_id,
        kind="kept",
        title="A user's deal",
        inputs={"amount_cents": 1},
        readings=[{"id": "A", "as_is": True, "rules": {}}],
        exercises=[],
        source="kept:SIM-0001",
        cr_id="CR-1042",
    )
    assert simulate.engine([kept, *ROWS]) == list(ROWS)
    assert simulate.hero([kept, *ROWS]) == simulate.hero(ROWS)
    assert simulate.marked([kept, *ROWS], "as_is") == simulate.marked(ROWS, "as_is")
    assert simulate.hero([kept]) is None
    only_kept = _generic(examples=[kept])
    card = next(
        c
        for c in views.for_you(only_kept, SOFIA.id).cards
        if isinstance(c, ApproveBehaviourCard)
    )
    assert card.simulation_id == SIM.id  # the simulation's, never the kept row


def test_an_approval_counts_for_the_current_simulation_only() -> None:
    approved = event(
        99,
        "behaviour_approved",
        as_person(SOFIA.id),
        data={"fingerprint": FINGERPRINT, "simulation_id": SIM.id},
    )
    found = views.approval(_generic(events=[approved]))
    assert found is not None
    assert found.simulation_id == SIM.id
    rerun = SIM.model_copy(update={"id": "SIM-0002"})
    assert views.approval(_generic(events=[approved], simulation=rerun)) is None
    assert views.approval(_generic(events=[approved], simulation=None)) is None
    seeded = bundle(cr=GENERIC, events=[approved])  # the engine's: no simulation ID
    assert views.approval(seeded) is not None


def test_approve_waits_while_protolab_simulates() -> None:
    assert simulate.simulating(_generic(simulation=None))
    assert not simulate.simulating(_generic())
    open_blocking = question(1, "rules.x", None, "asked")  # blocking in the fixture
    assert not simulate.simulating(_generic(simulation=None, questions=[open_blocking]))
    assert not simulate.simulating(bundle(cr=GENERIC))  # a seeded project


@pytest.mark.parametrize(("mark", "votes"), [("disagree", 1), ("close_call", None)])
def test_a_scenario_the_runs_split_on_leaves_the_expense_card(
    mark: str, votes: int | None
) -> None:
    cells = matrix().model_dump(mode="json")
    for cell in cells["cells"]:
        if cell["scenario"] == "S1":
            cell.update(votes=votes, agreement=mark, dissent=[])
    split = simulation_row(cells=cells)
    assert expense.simulated(_generic(simulation=split), AT) is None  # no lines left
    shown = expense.simulated(_generic(), AT)
    assert shown is not None
    assert (shown.kind, shown.unit) == ("simulation", "USD cents")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_price_writes_open_questions_and_the_guess_check_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(ORG, [SOFIA, AISHA])
    store.install(monkeypatch)
    rows = [
        question(1, "rules.a", None, "asked", blocking=False, options=OPTIONS),
        question(2, "rules.b", None, "asked", options=OPTIONS),  # the Clarifier's
        question(3, "rules.c", None, "asked", options=OPTIONS, detector="guess_check"),
        question(4, "rules.d", None, "confirmed", blocking=False, options=OPTIONS),
    ]
    store.questions = {q.id: q for q in rows}
    swept = [
        s.model_copy(update={"question": f"D{n}", "option": o})
        for n in (1, 2, 3, 4)
        for s, o in zip(D1, ["close"] * 18 + ["booking"] * 18, strict=True)
    ]
    session = cast("Session", None)
    assert await options.price(session, GENERIC, SIM, swept) == [rows[0].id, rows[2].id]
    stored = store.questions[rows[0].id].options[1]
    assert isinstance(stored, dict)
    assert isinstance(stored["priced"], dict)
    assert stored["priced"]["simulation_id"] == SIM.id
    elsewhere = GENERIC.model_copy(update={"fingerprint": "1" * 64})
    assert await options.price(session, elsewhere, SIM, swept) == []
    running = simulation_row(outcome=None)
    assert await options.price(session, GENERIC, running, swept) == []


def test_two_runs_price_from_the_picked_run_with_the_spread_across_both() -> None:
    """§12.9, pricing at k = 2: the figure is the picked run's (Run 2 here), the spread
    is across the two passing runs, and a refused call (None) prices nothing."""
    picks = [
        {"system": s, "run": 1, "verdict": "agree", "by": "code"}
        for s in ("code", "plan")
    ]
    row = SIM.model_copy(update={"picks": picks})
    swept = [
        Swept(
            question="D3",
            option=option,
            run=k,
            scenario=scenario,
            system="code",
            outputs={"commission_cents": base + k * 20 + (option == "b") * 500},
        )
        for option in ("a", "b")
        for scenario, base in (("S1", 1_000), ("S2", 0))
        for k in range(2)
    ] + [
        Swept(
            question="D3", option="b", run=0, scenario="S3", system="code", outputs=None
        )
    ]
    found = pricing.consequences(row, "D3", swept)
    assert found is not None
    assert (found["a"].figure, found["b"].figure) == (1_020, 1_520)  # Run 2's
    assert (found["a"].spread, found["b"].spread) == (20, 20)
    assert found["a"].changed_share == 1.0  # S1 and S2 move on Run 2; S3 unpriced


def test_a_consequence_reads_its_records_own_currency() -> None:
    """The 24 Nov review: money in each record's own currency (0.6.5) priced the
    options in the frame's ``XXX cents``; each option's unit is now its call's code."""
    f = frame()
    local = f.model_copy(
        update={
            "outputs": [
                OutputSpec(name="ccy", type="enum", values=["EUR", "INR"]),
                OutputSpec(
                    name="commission_cents",
                    type="int",
                    unit="XXX cents",
                    currency="ccy",
                ),
            ]
        }
    )
    row = simulation_row(frame=local.model_dump(mode="json"))
    swept = [
        s.model_copy(update={"outputs": {**(s.outputs or {}), "ccy": "EUR"}})
        for s in D2
    ]
    found = pricing.consequences(row, "D2", swept)
    assert found is not None
    assert {o.unit for o in found.values()} == {"EUR cents"}
