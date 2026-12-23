"""The guess check's pure half (ADR 0012 §5): an assumed param is a guess only when one
of its other values moves an output beyond the k runs' noise, and the sweep covers
assumed params before the rest."""

from typing import Any

from core.agents.protolab.schemas import Scalar
from core.agents.protolab.tests.world import frame, frame_dict
from core.cr.prototype.guess import found
from core.cr.prototype.inputs import decided
from core.cr.prototype.matrix import SweepRow, choices, guess_key, sweep_plan
from core.cr.tests.fixture import bundle, decision, question

ASSUMED: dict[str, Any] = {
    "name": "cap_cents",
    "value": 100,
    "source": {"assumed": [100, 200]},
}
KEY = guess_key("cap_cents")


def _frame(*extra: dict[str, Any]):
    return frame(params=[*frame_dict()["params"], ASSUMED, *extra])


def _rows(base: list[Scalar | None], other: list[Scalar | None]) -> list[SweepRow]:
    """One scenario and system: run i's output at option 0, then at option 1."""
    return [
        {
            "question": KEY,
            "option": option,
            "run": i,
            "scenario": "S1",
            "system": "erp",
            "outputs": None if v is None else {"pay": v},
        }
        for option, values in (("0", base), ("1", other))
        for i, v in enumerate(values)
    ]


def test_numbers_count_only_when_the_ranges_do_not_overlap() -> None:
    (moved,) = found(_frame(), _rows([10, 11, 10], [20, 21, 20]), 3, {"erp": 0})
    assert moved.change is not None
    assert (moved.change.base, moved.change.option, moved.change.figure) == (
        10,
        "1",
        20,
    )
    (noise,) = found(_frame(), _rows([10, 15, 10], [12, 14, 13]), 3, {"erp": 0})
    assert noise.complete
    assert noise.swept
    assert noise.change is None


def test_other_values_need_every_run_to_agree_on_a_new_one() -> None:
    (agreed,) = found(_frame(), _rows(["a", "a", "b"], ["c", "c", "c"]), 3, {"erp": 0})
    assert agreed.change is not None
    (split,) = found(_frame(), _rows(["a", "a", "a"], ["c", "c", "a"]), 3, {"erp": 0})
    assert split.change is None
    (same,) = found(_frame(), _rows(["a", "a", "b"], ["a", "a", "a"]), 3, {"erp": 0})
    assert same.change is None  # the base's majority


def test_a_failed_run_is_never_a_change_nor_proof_of_none() -> None:
    (failed,) = found(_frame(), _rows([10, 10, 10], [20, None, 20]), 3, {"erp": 0})
    assert (failed.change, failed.complete) == (
        None,
        False,
    )  # unresolved, never "no change"
    (unswept,) = found(_frame(), [], 3, {"erp": 0})
    assert (unswept.swept, unswept.change) == (False, None)


def test_a_base_with_no_majority_is_noise() -> None:
    (split,) = found(_frame(), _rows(["a", "b", "c"], ["b", "b", "b"]), 3, {"erp": 0})
    assert split.change is None


def test_choices_start_at_the_simulated_value_and_drop_repeats() -> None:
    repeated = {**ASSUMED, "source": {"assumed": [100, "100.00", 200, "200"]}}
    f = frame(params=[*frame_dict()["params"], repeated])
    assert choices(f, f.params[-1]) == {"0": 100, "1": 200}


def test_the_sweep_covers_assumed_params_before_the_rest() -> None:
    decided = {
        "name": "window",
        "value": "close",
        "source": {"decision": "D3", "by_option": {"close": "close", "book": "book"}},
    }
    params = [*frame_dict()["params"], decided, ASSUMED]
    plan, _ = sweep_plan(frame(params=params))
    assert [name for name, _ in plan] == ["credit_basis", "cap_cents", "window"]


def test_an_answer_binds_its_option_typed_or_a_typed_number() -> None:
    guess = question(
        3,
        "rules.rate",
        None,
        "confirmed",
        decision_id="D-1",
        detector="guess_check",
        options=[
            {"id": "0", "text": "0.08", "value": 0.08},
            {"id": "1", "text": "0.1", "value": 0.1},
        ],
    )
    answered = decision("D-1", "rules.rate", None, "CR-1042")
    for given, bound_as in (("0.1", 0.1), ("0.125", 0.125), ("12", 12), ("net", "net")):
        found = bundle(
            questions=[guess],
            decisions={"D-1": answered.model_copy(update={"value": given})},
        )
        (param,) = decided(found)[2]
        assert (param.name, param.value) == ("rate", bound_as)
        assert type(param.value) is type(bound_as)


def _money(base: list[Scalar], other: list[Scalar]) -> list[SweepRow]:
    """As ``_rows``, on the frame's money output (a material difference counts)."""
    return [
        {**r, "outputs": None if r["outputs"] is None else {"commission_cents": v}}
        for r, v in zip(_rows(base, other), [*base, *other], strict=True)
    ]


def test_two_runs_ask_when_every_passing_run_moves_against_its_own_baseline() -> None:
    """§12.9: each run against itself, so two models' spread can't hide a param; a
    cent of rounding isn't a move."""
    k2 = {"erp": 1}
    (moved,) = found(_frame(), _money([100, 900], [200, 1000]), 2, k2, per_run=True)
    assert moved.change is not None  # the k = 3 ranges overlap; each run moved
    assert (moved.change.base, moved.change.figure) == (900, 1000)  # the picked run's
    (one,) = found(_frame(), _money([100, 900], [200, 900]), 2, k2, per_run=True)
    assert one.change is None  # Run 2 didn't move: not every passing run
    assert one.complete
    (cent,) = found(_frame(), _money([100, 900], [101, 901]), 2, k2, per_run=True)
    assert cent.change is None


def test_with_one_passing_run_its_move_counts() -> None:
    (alone,) = found(
        _frame(), _money([100, None], [200, None]), 2, {"erp": 0}, per_run=True
    )
    assert alone.change is not None
    (half,) = found(
        _frame(), _money([100, 900], [200, None]), 2, {"erp": 0}, per_run=True
    )
    assert half.change is not None  # Run 2 ran one side only: Run 1's move counts
    assert not half.complete


def test_the_figures_are_a_run_that_ran_when_the_picked_one_didnt() -> None:
    (moved,) = found(
        _frame(), _money([100, None], [200, None]), 2, {"erp": 1}, per_run=True
    )
    assert moved.change is not None
    assert (moved.change.base, moved.change.figure) == (100, 200)  # Run 1's, never None
