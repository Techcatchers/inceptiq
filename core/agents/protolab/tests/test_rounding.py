"""A decimal output's rounding, by code (0.7.0, CR-1063): the frame check and its waiver,
check 1's reading of a rounding param's source, and the quantize per mode."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.agents.protolab import pick, rounding
from core.agents.protolab.accept import frame_problems
from core.agents.protolab.checks import same
from core.agents.protolab.schemas import Frame, OutputSpec
from core.agents.protolab.tests.world import INPUTS, REF, frame_dict

SHARE = {"name": "share", "type": "decimal", "unit": "ratio"}
RULE = {"places": "share_places", "mode": "share_mode"}
PLACES = {"name": "share_places", "value": 2, "source": {"assumed": [2, 4]}}
MODE = {"name": "share_mode", "value": "half_up", "source": {"assumed": ["half_up", "floor"]}}  # fmt: skip


def decimal_frame(share: dict[str, Any] | None = None, *extra: dict[str, Any]) -> Frame:
    base = frame_dict()
    out = share if share is not None else {**SHARE, "rounding": RULE}
    return Frame.model_validate(
        base
        | {
            "outputs": [*base["outputs"], out],
            "params": [*base["params"], *(extra or (PLACES, MODE))],
        }
    )


def test_a_decimal_output_with_its_rule_passes_and_dumps_it() -> None:
    built = decimal_frame()
    assert rounding.problems(built) == []
    assert frame_problems(built, INPUTS) == []
    assert built.outputs[1].model_dump()["rounding"] == RULE
    # an int output has none, and its dump is as before 0.7.0
    assert "rounding" not in built.outputs[0].model_dump()


@pytest.mark.parametrize(
    ("share", "extra", "refusal"),
    [
        (SHARE, (PLACES, MODE), "output share is a decimal: give its rounding"),
        (
            {**SHARE, "rounding": {"places": "nope", "mode": "share_mode"}},
            (MODE,),
            "output share's rounding names nope: no such param",
        ),
        (
            None,
            ({**PLACES, "source": {"assumed": [2, -1]}}, MODE),
            "param share_places is output share's places",
        ),
        (
            None,
            (PLACES, {**MODE, "value": "nearest", "source": {"assumed": ["nearest", "up"]}}),
            "param share_mode is output share's mode",
        ),
    ],
)  # fmt: skip
def test_the_rule_is_required_and_holds_valid_params(
    share: dict[str, Any] | None, extra: tuple[dict[str, Any], ...], refusal: str
) -> None:
    built = decimal_frame(share, *extra)
    assert any(p.startswith(refusal) for p in frame_problems(built, INPUTS))


def test_an_int_output_has_no_rule() -> None:
    base = frame_dict()
    cents = {**base["outputs"][0], "rounding": RULE}
    built = Frame.model_validate(
        base | {"outputs": [cents], "params": [*base["params"], PLACES, MODE]}
    )
    assert rounding.problems(built) == [
        "output commission_cents is of type int: leave rounding null"
    ]


def test_the_last_reply_is_let_through_without_its_rule() -> None:
    """The frame's one retry, then waived: the output stays unrounded and the pipeline
    keeps the problems as the refusals (``pipeline._framed``)."""
    built = decimal_frame(SHARE)
    assert any("give its rounding" in p for p in frame_problems(built, INPUTS))
    assert frame_problems(built, INPUTS, last=True) == []
    assert rounding.rules(built, {}) == {"share": None}


@pytest.mark.parametrize(
    ("source", "places", "mode", "ok"),
    [
        ({"request": "rounded up to whole units"}, 0, "ceiling", True),
        ({"request": "rounded up to whole units"}, 0, "up", True),
        ({"request": "rounded up to whole units"}, 2, "up", False),  # not whole
        ({"request": "rounded up to whole units"}, 0, "half_up", False),
        ({"request": "to the cent"}, 2, None, True),
        ({"request": "to 3 decimal places"}, 3, None, True),
        ({"request": "to one decimal place"}, 1, None, True),
        ({"request": "to one decimal place"}, 2, None, False),
        ({"cite": REF, "lines": [13]}, 0, None, False),  # round(x): no figure
    ],
)
def test_check_1_reads_a_rounding_rule_in_its_source(
    source: dict[str, Any], places: int, mode: str | None, ok: bool
) -> None:
    request = (
        "Pay safety stock rounded up to whole units, to the cent, to 3 decimal places,"
        " to one decimal place."
    )
    params = [
        {**PLACES, "value": places, "source": source},
        {**MODE, "value": mode or "half_up", "source": source if mode else MODE["source"]},
    ]  # fmt: skip
    built = decimal_frame(None, *params)
    problems = frame_problems(built, replace(INPUTS, request=request))
    assert (not [p for p in problems if "share_" in p]) == ok, problems


@pytest.mark.parametrize(
    ("text", "places", "mode"),
    [
        ("x.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)", 2, "half_up"),
        ("round(x, 2)", 2, None),
        ("rounding=ROUND_CEILING", None, "ceiling"),
        ("math.floor(x)", None, "floor"),
        ("decimal.ROUND_HALF_EVEN", None, "half_even"),
        ("ROUND(Revenue * Rate, 2)", 2, None),  # a planning formula
        ("round(Decimal(a) * rate, 3)", 3, None),
        ("x.quantize(Decimal('1'))", 0, None),
        ("rounding=ROUND_UP", None, "up"),
        ("rounding=ROUND_DOWN", None, "down"),
        ("rounding=ROUND_FLOOR", None, "floor"),
        ("math.ceil(x)", None, "ceiling"),
        ("rounded half away from zero", None, "half_up"),
        ("rounded to the nearest cent", 2, "half_up"),
        ("shown to 2dp", 2, None),
        ("rounded half down", None, "half_down"),
        ("rounding=ROUND_HALF_DOWN", None, "half_down"),
        ("rounded up to the nearest cent", 2, "up"),
        # CR-1075 (0.7.4): a planning formula's three-part ROUND, and D6's words
        (
            "ROUND('Consensus Forecast - Time'.Units * Geo Lookup, 0, NEAREST)",
            0,
            "half_up",
        ),
        ("ROUND(Volume, 2, NEAREST)", 2, "half_even"),
        ("ROUND(Volume, 1, DOWN)", 1, "down"),
        ("ROUND(Volume, 0, DOWN)", 0, "floor"),
        ("Round to whole kilograms", 0, None),
        ("rounded to the nearest whole", 0, None),
    ],
)
def test_cited_code_holds_its_own_rounding(
    text: str, places: int | None, mode: str | None
) -> None:
    if places is not None:
        assert rounding.held("places", places, text)
    if mode is not None:
        assert rounding.held("mode", mode, text)
        if mode != "up":  # never a substring's guess
            assert not rounding.held("mode", "up", text)


@pytest.mark.parametrize(
    ("role", "value", "text"),
    [
        ("places", 2, "Pay from Q2"),
        ("places", 2, "Ship within 2 days"),
        ("places", 0, "    if stock > 0:"),
        ("places", 0, "Bill the whole order"),
        ("places", 0, "the whole region"),
        ("places", 2, "ROUND(Volume, 0, NEAREST)"),
        ("mode", "up", "ROUND(Volume, 0, NEAREST)"),
        ("mode", "half_up", "ROUND(Volume, 0, UP)"),
        ("places", 1, "for n in range(1, count):"),
        ("places", 2, "x.quantize(Decimal('0.1'))"),  # a quantum of 1 place
        ("mode", "floor", "Pay a floor of $500"),
        ("mode", "ceiling", "Up to a ceiling of $50,000"),
        ("mode", "half_up", "Ship from the nearest warehouse"),
        ("mode", "ceiling", "rounding=ROUND_UP"),
        ("mode", "floor", "rounding=ROUND_DOWN"),
        ("mode", "up", "rounded half away from zero"),
        ("mode", "up", "Prices go up next quarter"),
        ("mode", "up", "rounding=ROUND_HALF_UP"),
        ("mode", "half_up", "rounded up to the nearest cent"),  # a direction named
        ("mode", "half_even", "rounded down to the nearest cent"),
        ("mode", "floor", "A floor (minimum) of $500"),
        ("mode", "ceiling", "a ceiling (cap) of $10k"),
        ("mode", "half_up", "rounded half down"),
        ("places", 2, "0.2 decimal places"),  # no digit after a point
    ],
)
def test_unrelated_text_holds_no_rounding(role: Any, value: Any, text: str) -> None:
    """Every reading is anchored to a rounding construct (the second review's
    probes)."""
    assert not rounding.held(role, value, text)


def test_a_param_is_one_role_and_a_bad_alternative_rounds_no_call() -> None:
    both = {**SHARE, "rounding": {"places": "share_places", "mode": "share_places"}}
    assert any(
        "named as both places and mode" in p
        for p in rounding.problems(decimal_frame(both))
    )
    bad = {**PLACES, "source": {"assumed": [2, -1]}}  # its value is fine, one isn't
    built = decimal_frame(None, bad, MODE)
    assert rounding.rules(built, {"share_places": 2, "share_mode": "half_up"}) == {
        "share": None
    }
    assert rounding.rules(decimal_frame(), {"share_places": 2, "share_mode": "up"}) == {
        "share": (2, "up")
    }
    assert rounding.unrounded(decimal_frame()) == {"share": None}


def test_a_rule_reads_in_code_s_words() -> None:
    assert rounding.described((1, "down")) == "Rounded toward zero to 1 decimal place"
    assert rounding.described((2, "floor")) == "Rounded down to 2 decimal places"
    assert rounding.described((0, "ceiling")) == "Rounded up to a whole number"


@pytest.mark.parametrize(
    ("value", "rule", "want"),
    [
        (Decimal("0.01825741858350553711523232609"), (2, "half_up"), "0.02"),
        (Decimal("492950.3017546495021112728045"), (2, "half_even"), "492950.30"),
        (Decimal("0E-26"), (2, "half_up"), "0.00"),
        (Decimal("0E-26"), None, "0"),  # no rule: plain, never rounded
        (Decimal("1.5E+3"), None, "1500"),
        (Decimal("1.234E-7"), None, "0.0000001234"),
        (Decimal("12.50"), None, "12.50"),  # as stored before 0.7.0
        (Decimal("-1.005"), (2, "half_up"), "-1.01"),
        (Decimal("-1.005"), (2, "half_even"), "-1.00"),
        (Decimal("-1.001"), (2, "up"), "-1.01"),
        (Decimal("-1.009"), (2, "down"), "-1.00"),
        (Decimal("-1.009"), (2, "ceiling"), "-1.00"),
        (Decimal("-1.001"), (2, "floor"), "-1.01"),
        (Decimal("-0.001"), (2, "ceiling"), "0.00"),  # no negative zero
        (Decimal("2.1"), (0, "ceiling"), "3"),
        (Decimal("0.125"), (2, "half_down"), "0.12"),
        (Decimal("-0.125"), (2, "half_down"), "-0.12"),
        (Decimal("0"), (7, "ceiling"), "0.0000000"),
        ("0.125", (2, "half_even"), "0.12"),  # text, as a stand-in sandbox gives it
        (Decimal("1E+30"), (2, "half_up"), "1000000000000000000000000000000.00"),
        (Decimal("1.23E-45"), (2, "half_up"), "0.00"),  # tiny: rounded too
        (Decimal("1.23E-45"), None, "1.23E-45"),  # unrounded: no page of zeros
        ("not a number", (2, "half_up"), "not a number"),
    ],
)
def test_quantize_per_mode(value: Any, rule: rounding.Rule | None, want: str) -> None:
    assert rounding.rounded(value, rule) == want


@given(
    st.decimals(allow_nan=False, allow_infinity=False, min_value=-(10**12), max_value=10**12),
    st.integers(0, rounding.MAX_PLACES),
    st.sampled_from(sorted(rounding.MODES)),
)  # fmt: skip
def test_a_rounded_figure_has_its_places_and_no_exponent(
    value: Decimal, places: int, mode: str
) -> None:
    got = rounding.rounded(value, (places, mode))
    assert isinstance(got, str)
    assert "E" not in got.upper()
    assert Decimal(got).as_tuple().exponent == -places
    assert abs(Decimal(got) - value) <= Decimal(1).scaleb(-places)  # one place
    assert rounding.rounded(got, (places, mode)) == got  # idempotent


def test_an_exponent_form_compares_by_value() -> None:
    """A row stored before 0.7.0 kept ``0E-26``; a run since stores ``0``."""
    assert same("0E-26", "0")
    assert same("1.5E+3", "1500")
    assert not same("0E-26", "0.01")
    assert rounding.plain("Free text, e and all") == "Free text, e and all"


@pytest.mark.parametrize("mode", ["down", "ceiling", "floor", "up"])
def test_noise_in_the_last_digit_is_no_close_call(mode: str) -> None:
    """Major 3 (third review): 1/3*3 is 0.99…9 in ``Decimal``, and 1 + 1E-27 is noise
    the other way; both settle half-even before the mode, so neither reads apart from
    1 at 1 place, and ``pick.differs`` sees no difference."""
    noisy = [Decimal(1) / Decimal(3) * 3, Decimal("1.000000000000000000000000001")]
    shown = {rounding.rounded(v, (1, mode)) for v in [*noisy, Decimal(1)]}
    assert shown == {"1.0"}
    spec = OutputSpec(name="share", type="decimal", unit="ratio")
    a, b = (rounding.rounded(v, (1, mode)) for v in noisy)
    assert not pick.differs(a, b, spec)
