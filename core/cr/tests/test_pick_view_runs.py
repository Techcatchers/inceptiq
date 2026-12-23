"""The two-run Simulate's per-run fields (ADR 0012 §12.12), read on demand from what the
row stores: each run's own lines, cites and params read per system, the close call's
question text and its answerer, the contract pick's ``left_out`` and ``total``, and
which run wrote the frame. A k = 3 row and an old two-run row read them empty, false or
null, and nothing crashes."""

from core.agents.protolab.case_schemas import StoredCases
from core.agents.protolab.schemas import Cite, Line, Run
from core.cr import pick_view
from core.cr.bundle import person_ref
from core.cr.sim_view import simulation_out
from core.cr.tests.fixture import AISHA, LENA, TOMAS, bundle, decision, question
from core.cr.tests.simulation_factory import CITE, runs, simulation_row
from core.cr.tests.test_pick_view import PICKS, two_run_row
from core.db.cr_rows import AnswerRow

TODAY = [Line(text="Commission is paid on the gross amount")]
AFTER = [Line(text="Commission is paid net of credits", when="a credit was posted")]
AS_IS_CITE = Cite(ref=CITE, lines=[40, 44])
TO_BE_CITE = Cite(ref=CITE, lines=[41])


def _with_lines(run: Run) -> Run:
    """``run`` with its code system's lines and cites, as a 0.4.0 run stores them."""
    logic = [
        rl.model_copy(
            update={
                "logic": rl.logic.model_copy(
                    update={
                        "today": TODAY,
                        "after": AFTER,
                        "as_is": rl.logic.as_is.model_copy(
                            update={"cites": [AS_IS_CITE, TO_BE_CITE]}
                        ),
                        "to_be": rl.logic.to_be.model_copy(
                            update={"cites": [TO_BE_CITE]}
                        ),
                    }
                )
            }
        )
        if rl.logic.system == "code"
        else rl
        for rl in run.logic
    ]
    return run.model_copy(update={"logic": logic})


def _dumped(found: list[Run]) -> list[object]:
    return [r.model_dump(mode="json") for r in found]


def test_each_run_shows_its_own_lines_cites_and_params_read() -> None:
    one, two = runs()[:2]
    missing = two.model_copy(update={"logic": two.logic[:1]})  # no plan logic
    row = two_run_row(runs=_dumped([_with_lines(one), missing]))
    first, second = simulation_out(row).runs
    code, plan = first.systems
    assert (code.today, code.after) == (TODAY, AFTER)
    assert code.cites == [AS_IS_CITE, TO_BE_CITE]  # today's then the changed, once
    assert [(p.name, p.used) for p in code.params_read] == [
        ("rate", True),  # the changed program
        ("current_rate", True),  # today's
        ("credits_after_payout", False),
    ]
    assert (plan.today, plan.after, plan.cites) == ([], [], [])  # stored none
    assert len(plan.params_read) == 3
    gone = second.systems[1]
    assert (gone.ok, gone.checks, gone.today, gone.cites, gone.params_read) == (
        False, [], [], [], [],
    )  # fmt: skip


def test_params_read_is_empty_without_a_frame() -> None:
    (code,) = pick_view.run_systems(runs()[0], ["code"])
    assert code.params_read == []
    assert code.cites == []


def test_the_close_calls_question_text_and_who_answered_it() -> None:
    asked = question(3, "reading.plan", "Finance", "confirmed", decision_id="D-0200")
    answered = [PICKS[0], PICKS[1].model_copy(update={"by": "answer", "run": 1})]
    row = two_run_row(picks=[p.model_dump(mode="json") for p in answered])
    held = bundle(
        questions=[asked],
        decisions={"D-0200": decision("D-0200", "reading.plan", TOMAS.id, "CR-1042")},
        answers={},
    )
    by = pick_view.answered(held)
    assert by == {asked.id: person_ref(TOMAS)}
    out = simulation_out(row, questions=[asked], answered_by=by)
    code, plan = out.picks
    assert plan.question is not None
    assert (plan.question.text, plan.question.state) == (
        "About reading.plan?",
        "answered",
    )
    assert (plan.answered_by, code.answered_by) == (person_ref(TOMAS), None)
    signed = pick_view.contract_picks(row, {asked.id: asked}, by)
    assert [p.answered_by for p in signed] == [None, person_ref(TOMAS)]


def test_the_answerer_falls_back_to_the_latest_answer_and_open_is_nobody() -> None:
    settled = question(3, "reading.plan", "Finance", "confirmed")
    still = question(4, "reading.code", "Finance", "asked")
    given = [
        AnswerRow.model_validate(
            {
                "id": f"00000000-0000-0000-0000-00000000000{n}",
                "question_id": q.id,
                "person_id": who.id,
                "option_id": "close",
                "other_text": None,
                "card_version": 1,
                "at": settled.asked_at,
            }
        )
        for n, (q, who) in enumerate(((settled, LENA), (settled, AISHA), (still, LENA)))
    ]
    held = bundle(
        questions=[settled, still],
        decisions={},
        answers={settled.id: given[:2], still.id: given[2:]},
    )
    assert pick_view.answered(held) == {settled.id: person_ref(AISHA)}
    out = simulation_out(two_run_row(), questions=[still], answered_by={})
    assert out.picks[1].answered_by is None  # its question Q-1042-03 isn't settled


def test_the_contract_pick_carries_left_out_and_total() -> None:
    left = [PICKS[0], PICKS[1].model_copy(update={"left_out": True})]
    row = two_run_row(picks=[p.model_dump(mode="json") for p in left])
    code, plan = pick_view.contract_picks(row, {})
    assert (code.left_out, code.total) == (False, {"1": 13, "2": 19.5})
    assert (plan.left_out, plan.total, plan.run) == (True, {"1": 18, "2": 17.5}, None)


def test_which_run_wrote_the_frame_follows_the_stored_cases() -> None:
    usual = StoredCases(accepted=None).model_dump(mode="json")
    swapped = StoredCases(run=1, accepted=None).model_dump(mode="json")
    old = {"accepted": None}  # before ``run`` was stored: Run 2 wrote the cases
    for cases, wrote in ((usual, [True, False]), (swapped, [False, True])):
        assert [
            r.wrote_frame for r in simulation_out(two_run_row(cases=cases)).runs
        ] == (wrote)
    assert [r.wrote_frame for r in simulation_out(two_run_row(cases=old)).runs] == [
        True,
        False,
    ]


def test_a_k3_row_reads_the_new_fields_empty_and_false() -> None:
    out = simulation_out(simulation_row())  # canonical, no picks, no cases
    assert [r.wrote_frame for r in out.runs] == [False, False, False]
    code = out.runs[0].systems[0]
    assert (code.today, code.after, code.cites) == ([], [], [])
    assert [p.used for p in code.params_read] == [True, True, False]
    assert out.picks == []
    assert pick_view.contract_picks(simulation_row(), {}, {}) == []


def test_an_old_two_run_row_renders_with_nulls() -> None:
    out = simulation_out(two_run_row())  # no cases, no lines, no answers passed
    assert [r.wrote_frame for r in out.runs] == [False, False]
    assert all(s.today == [] and s.cites == [] for r in out.runs for s in r.systems)
    assert [p.answered_by for p in out.picks] == [None, None]
    assert [p.question for p in out.picks] == [None, None]  # no questions passed
