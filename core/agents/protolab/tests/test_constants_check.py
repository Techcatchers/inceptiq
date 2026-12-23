"""Check 11 (PROTOLAB 0.5.0): the constants the cited code computes with are the frame's
``cite`` params, else the frame gets one retry naming them, waived on the last reply.
``pricing-rule``'s shape (the 21 Nov refusals): a tier's quantity, a percentage and its
divisor written as literals."""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.agents.protolab import constants_check
from core.agents.protolab.accept import frame_problems, hinted
from core.agents.protolab.inputs import Piece, SystemIn
from core.agents.protolab.tests.world import INPUTS, SYSTEM, frame, frame_dict

REF = "demo/selling:selling/pricing_rule.py#apply_pricing_rule"
PRICING = Piece(
    ref=REF,
    path="selling/pricing_rule.py",
    start_line=40,
    lines=(
        "def apply_pricing_rule(item, customer_group):",
        '    """Discount an order line by the active pricing rule."""',
        "    min_qty = 50",
        "    discount_percentage = 3",
        "    total = item.rate_cents * item.qty",
        '    if customer_group != "Wholesale" or item.qty < min_qty:',
        "        return total",
        "    return total - round(total * discount_percentage / 100)",
    ),
)
WITH_PRICING = replace(
    INPUTS,
    systems=(
        *INPUTS.systems,
        SystemIn(SYSTEM.ref.model_copy(update={"id": "code:demo"}), (PRICING,)),
    ),
)


def cited(name: str, value: float, line: int) -> dict[str, object]:
    return {"name": name, "value": value, "source": {"cite": REF, "lines": [line]}}


DECLARED = [
    cited("min_qty_today", 50, 42),
    cited("discount_percentage", 3, 43),
    cited("percent_divisor", 100, 47),
]
CITES = [*frame_dict()["cites"], REF]


def piece(path: str, *lines: str, module: str | None = None) -> Piece:
    return Piece(ref="r", path=path, start_line=1, lines=lines, module=module)


def test_a_tier_slice_names_each_constant_with_its_line() -> None:
    assert constants_check.constants(PRICING) == {"50": [42], "3": [43], "100": [47]}
    found = frame_problems(frame(cites=CITES), WITH_PRICING)
    assert [p.split(" has no param")[0] for p in found] == [
        f"constant 50 on {REF} line 42",
        f"constant 3 on {REF} line 43",
        f"constant 100 on {REF} line 47",
    ]
    assert f'source {{"cite": "{REF}", "lines": [47]}}' in found[2]


def test_only_the_pieces_the_frame_cites_are_read() -> None:
    assert frame_problems(frame(), WITH_PRICING) == []  # pricing sent, not cited


def test_a_frame_that_declares_them_passes() -> None:
    declared = frame(params=[*frame_dict()["params"], *DECLARED], cites=CITES)
    assert frame_problems(declared, WITH_PRICING) == []


def test_the_change_s_own_value_covers_no_constant_of_today() -> None:
    """A request's 100 units isn't today's divisor: only a cite or a contract covers."""
    request = {"name": "min_qty", "value": 100, "source": {"request": "100 units"}}
    inputs = replace(WITH_PRICING, request=f"{INPUTS.request} 100 units")
    framed = frame(params=[*frame_dict()["params"], request], cites=CITES)
    assert any(p.startswith("constant 100 ") for p in frame_problems(framed, inputs))


def test_the_last_reply_waives_it() -> None:
    assert frame_problems(frame(cites=CITES), WITH_PRICING)
    assert frame_problems(frame(cites=CITES), WITH_PRICING, last=True) == []


@pytest.mark.parametrize(
    ("given_piece", "found"),
    [
        (  # Python, parsed: the sandbox lint's rule, less what is no rule
            piece(
                "p.py",
                "    def f(self, r):",
                '        """A rate of 0.25 per 3 days."""',
                "        if r.status_code == 404 or sys.version_info >= (3, 8):",
                "            return None  # 7 * 7",
                "        x = r.v * 1e-9 + r.w[2] + sum(range(10)) + send(timeout=30)",
                "        y = round(r.a, 2) + Decimal('0.03') + Decimal('1')",
                "        r.amt *= 1.05",
                "        return x // 4",
            ),
            {"2": [6], "0.03": [6], "1.05": [7], "4": [8]},
        ),
        (  # a slice that doesn't parse is read as text; Python's // isn't a comment
            piece("p.py", "    if x:", "  y = z * 3 // 4", "TIERS = [(500, 0.1)]"),
            {"3": [2], "4": [2], "500": [3], "0.1": [3]},
        ),
        (
            piece(
                "a.ts",
                "// rate 0.5 * 2",
                "const rate = 0.07; /* 3 * 4 */",
                "if (res.status === 200) { x = y * 12 }",
                "total += 1.5e-3 * x",
            ),
            {"0.07": [2], "12": [3]},
        ),
        (
            piece("a.php", "<?php # 9 * 9", "$cap = 500;", "$x = $y * 1.2; // 7 * 7"),
            {"500": [2], "1.2": [3]},
        ),
        (  # augmented assignment; the tail of a call isn't an assignment
            piece("a.js", "total *= 1.08;", "  rate=3)", "  timeout=30,"),
            {"1.08": [1]},
        ),
        (piece("Payout / Rate", "0.06", module="Payout"), {"0.06": [1]}),
        (
            piece("Payout / C", "IF Qty >= 50 THEN P * 0.97 ELSE P", module="Payout"),
            {"50": [1], "0.97": [1]},
        ),
        (piece("a.js", 'if (app.version > 2) { f("x * 3") }'), {}),
    ],
    ids=["python", "unparsed", "ts", "php", "augmented", "formula", "if", "skipped"],
)
def test_what_counts_as_a_constant(
    given_piece: Piece, found: dict[str, list[int]]
) -> None:
    assert constants_check.constants(given_piece) == found


@given(st.lists(st.sampled_from(["50", "3", "100"]), unique=True))
def test_only_the_constants_left_out_are_named(declared: list[str]) -> None:
    line = {"50": 42, "3": 43, "100": 47}
    params = [cited(f"c_{v}", float(v), line[v]) for v in declared]
    framed = frame(params=[*frame_dict()["params"], *params], cites=[REF])
    named = {p.split()[1] for p in constants_check.problems(framed, {REF: PRICING})}
    assert named == {"50", "3", "100"} - set(declared)


def test_the_list_is_capped() -> None:
    lines = tuple(f"x{n} = {n + 2}" for n in range(12))
    found = constants_check.problems(frame(cites=["r"]), {"r": piece("p.py", *lines)})
    assert len(found) == constants_check.MAX_LISTED + 1
    assert found[-1] == "and 4 more constants of the sent code"


HUNDRED = "line 8: numeric literal 100: make it a parameter"


@pytest.mark.parametrize(
    ("extra", "problem", "hint"),
    [
        (DECLARED, HUNDRED, 'params["percent_divisor"]'),
        (
            DECLARED,
            "line 2: number '3' in a string: make it a parameter",
            'params["discount_percentage"]',
        ),
        (  # a request's 100 is the change's figure, not today's divisor
            [{"name": "min_qty", "value": 100, "source": {"request": "100 units"}}],
            HUNDRED,
            None,
        ),
        (
            [{"name": "cap", "value": 100, "source": {"assumed": [100, 200]}}],
            HUNDRED,
            None,
        ),
        ([cited("credit", -100, 47)], HUNDRED, None),  # the sign is kept
        ([*DECLARED, cited("again", 100, 47)], HUNDRED, None),  # two hold it
        (
            [{"name": "rate", "value": 100, "source": {"contract": "CR-1042 v2"}}],
            HUNDRED,
            'params["rate"]',
        ),
    ],
    ids=["cite", "string", "request", "assumed", "sign", "two", "contract"],
)
def test_a_logic_retry_names_the_one_param_holding_the_literal(
    extra: list[dict[str, object]], problem: str, hint: str | None
) -> None:
    framed = frame(params=[*frame_dict()["params"], *extra])
    got = hinted(problem, framed)
    if hint is None:
        assert got == problem
    else:
        assert hint in got
        assert "make it a parameter" not in got
    if hint == 'params["percent_divisor"]':
        assert got == (
            'line 8: numeric literal 100: read params["percent_divisor"], the frame\'s'
            f" param that holds 100 ({REF} lines [47])"
        )
