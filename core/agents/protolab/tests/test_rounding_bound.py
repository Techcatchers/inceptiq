"""PROTOLAB 0.7.2 (CR-1065's SIM-0057, 25 Nov): a rounding param answered through
PROTOLAB's own guess question ("What should days_rounding_places be?" → "2") is bound
by code from the decision, so check 1 doesn't read the decision's text for a rounding
construct; check 7 holds the value instead. Both models' frames were refused twice
on it before, so nothing ran."""

from dataclasses import replace

from core.agents.protolab.accept import frame_problems
from core.agents.protolab.inputs import DecisionIn
from core.agents.protolab.params import FromDecision, Param
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.test_rounding import SHARE, decimal_frame
from core.agents.protolab.tests.world import INPUTS

RULE = {"places": "share_places", "mode": "share_mode"}
D11 = DecisionIn(
    "D11",
    "rules.share_places",
    "What should share_places be? Nobody decided it, so PROTOLAB assumed 2.",
    "2",
)
D12 = DecisionIn(
    "D12",
    "rules.share_mode",
    "What should share_mode be? Nobody decided it, so PROTOLAB assumed half_up.",
    "half_up",
)
BOUND = (
    Param(name="share_places", value=2, source=FromDecision(decision="D11")),
    Param(name="share_mode", value="half_up", source=FromDecision(decision="D12")),
)
INPUTS_BOUND = replace(INPUTS, decisions=(D11, D12), bound=BOUND)


def _frame(places: int) -> Frame:
    return decimal_frame(
        {**SHARE, "rounding": RULE},
        {"name": "share_places", "value": places, "source": {"decision": "D11"}},
        {"name": "share_mode", "value": "half_up", "source": {"decision": "D12"}},
    )


def _about_share(problems: list[str]) -> list[str]:
    return [p for p in problems if "share_" in p]


def test_a_bound_rounding_param_is_held_by_check_7_not_by_its_decisions_words() -> None:
    built = _frame(2)
    assert _about_share(frame_problems(built, INPUTS_BOUND)) == []


def test_a_decided_rounding_param_off_its_binding_is_still_refused() -> None:
    built = _frame(3)  # the model wrote 3 where the decision says 2
    found = _about_share(frame_problems(built, INPUTS_BOUND))
    assert any("bound param share_places must keep value 2" in p for p in found)
    assert any("param share_places: 3 isn't in decision D11's text" in p for p in found)


def test_unbound_the_decisions_words_must_hold_the_rounding() -> None:
    unbound = replace(INPUTS_BOUND, bound=())
    found = _about_share(frame_problems(_frame(2), unbound))
    assert "param share_places: 2 isn't in decision D11's text" in found
