"""The Evaluation eval's worlds (ADR 0012 §12.10), synthetic: five of the simulate dev
set's systems (their slices and line items, as recorded), each with the frame Run 1
would write, Run 2's cases, the original program a passing run would write (scripted,
not a model's), and the mutations code makes of its to-be. ``evaluate_build`` runs
every program in-process, checks it with the real gates and builds the cases.

A mutation still passes every gate but reads differently. ``wins`` names the sections
the original wins by construction; every other section is ``both``. ``explanation`` is
in ``wins`` when the kept after lines name the behaviour the mutation changed, since
the mutated run's lines then contradict its own outputs (rubric level 2).
"""

from dataclasses import dataclass, field
from typing import Any

from core.agents.protolab.eval_schemas import Section

type Edit = tuple[str, str]


@dataclass(frozen=True)
class Mutation:
    kind: str
    """``param_swap``, ``boundary_flip``, ``term_drop`` or ``rounding`` (§12.10)."""
    edits: tuple[Edit, ...]
    """``(old, new)`` on the original to-be's code; each ``old`` must occur."""
    wins: tuple[Section, ...]


@dataclass(frozen=True)
class World:
    name: str
    dev_case: str
    """The simulate dev case whose request and systems it reads."""
    frame: dict[str, Any]
    """Run 1's frame, its records and scenarios with Run 2's cases (``R2-``) added."""
    as_is: str
    to_be: str
    cites: dict[str, list[int]]
    """``{as_is, to_be}``: the cited lines of the one piece the world reads."""
    ref: str
    today: str
    after: str
    why: str
    mutations: dict[str, Mutation]
    equivalent: tuple[Edit, ...]
    """A rewrite of the to-be that gives the same figures on every case."""
    duplicates: dict[str, str] = field(default_factory=dict[str, str])
    """Run 2's cases that test nothing Run 1's don't: ``{scenario: of}``."""
    draft: tuple[Edit, ...] = ()
    """A patch's hunk lines for the original, ``(old, new)`` per changed slice line."""


STEP = (
    "    trace = []\n"
    "    def step(label, node, value, uses):\n"
    "        trace.append({'step': len(trace) + 1, 'label': label, 'node': node,"
    " 'value': value, 'uses': uses})\n"
    "        return len(trace)\n"
)
HEAD = (
    "from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP\n\n"
    "def percent(x):\n    return Decimal(x).scaleb(-1).scaleb(-1)\n\n"
    "def run(record, params):\n" + STEP
)
CENTS = "USD cents"


def _done(output: str) -> str:
    return f"    return {{'outputs': {{'{output}': pay}}, 'trace': trace}}\n"


def _int(name: str, unit: str | None = CENTS) -> dict[str, Any]:
    return {"name": name, "type": "int", "unit": unit}


def _scenario(sid: str, kind: str, title: str, record: str) -> dict[str, Any]:
    return {
        "id": sid,
        "kind": kind,
        "title": title,
        "record_id": record,
        "exercises": [],
    }


def _frame(  # noqa: PLR0913 - a frame's parts, by name
    entity: str,
    fields: list[dict[str, Any]],
    output: str,
    params: list[dict[str, Any]],
    rows: list[tuple[str, str, str, dict[str, Any]]],
    *,
    statement: str,
    ref: str,
) -> dict[str, Any]:
    """``rows``: ``(scenario, kind, title, record)``, the record's id derived."""
    records, scenarios = [], []
    for sid, kind, title, record in rows:
        rid = record.pop("id")
        records.append({"id": rid, **record})
        scenarios.append(_scenario(sid, kind, title, rid))
    return {
        "record_schema": {"entity": entity, "fields": fields},
        "outputs": [_int(output)],
        "params": params,
        "records": records,
        "scenarios": scenarios,
        "statement": statement,
        "cites": [ref],
    }


def _cite(ref: str, line: int) -> dict[str, Any]:
    return {"cite": ref, "lines": [line]}


# -- commission (commission-cr1042) ---------------------------------------------------

C_REF = "demo/commission:commission/payout.py#commission_for"
C_NET = "max(amount - record['credits_cents'], 0)"
# fmt: off
_C_ROWS = [
    ("S1", "normal", "A deal with no credits", {"id": "DL-4471", "amount_cents": 30_000_000, "credits_cents": 0}),
    ("S2", "exception", "A deal with part of it credited", {"id": "DL-4519", "amount_cents": 10_000_000, "credits_cents": 2_000_000}),
    ("S3", "exception", "Credits equal to the deal", {"id": "DL-4502", "amount_cents": 5_000_000, "credits_cents": 5_000_000}),
    ("S4", "normal", "An amount that doesn't split evenly", {"id": "DL-4540", "amount_cents": 1_234_569, "credits_cents": 0}),
    ("R2-01", "normal", "Another deal with no credits", {"id": "R2-01", "amount_cents": 4_000_000, "credits_cents": 0}),
    ("R2-02", "exception", "Credits larger than the deal", {"id": "R2-02", "amount_cents": 3_000_000, "credits_cents": 4_500_000}),
    ("R2-03", "exception", "A second deal with part of it credited", {"id": "R2-03", "amount_cents": 2_000_000, "credits_cents": 500_000}),
]
# fmt: on
COMMISSION = World(
    name="commission",
    dev_case="commission-cr1042",
    ref=C_REF,
    frame=_frame(
        "deal",
        [_int("amount_cents"), _int("credits_cents")],
        "commission_cents",
        [
            {"name": "rate", "value": 0.08, "source": {"request": "8%"}},
            {"name": "current_rate", "value": 0.06, "source": _cite(C_REF, 22)},
        ],
        _C_ROWS,
        statement="Pay 8% commission on closed deals, net of customer credits.",
        ref=C_REF,
    ),
    as_is=HEAD + "    amount = record['amount_cents']\n"
    "    s = step('Deal amount', 'amount_cents', amount, ['amount_cents'])\n"
    "    rate = Decimal(str(params['current_rate']))\n"
    "    pay = int((Decimal(amount) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))\n"
    f"    step('Commission at the current rate', '{C_REF}', pay, [s, 'current_rate'])\n"
    + _done("commission_cents"),
    to_be=HEAD + "    amount = record['amount_cents']\n"
    f"    net = {C_NET}\n"
    "    s = step('Amount net of credits', 'amount_cents', net, ['amount_cents', 'credits_cents'])\n"
    "    rate = Decimal(str(params['rate']))\n"
    "    pay = int((Decimal(net) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))\n"
    "    step('Commission', 'commission_cents', pay, [s, 'rate'])\n"
    + _done("commission_cents"),
    cites={"as_is": [22, 24], "to_be": [22, 23, 24]},
    today="Pays the current rate on the gross deal amount",
    after="Pays the new rate on the deal amount net of customer credits",
    why="The rate and the amount it applies to change",
    mutations={
        "param_swap": Mutation(
            "param_swap",
            (("params['rate']", "params['current_rate']"),),
            ("logic", "params", "explanation"),
        ),
        "term_drop": Mutation(
            "term_drop", ((C_NET, "amount"),), ("logic", "edge_cases", "explanation")
        ),
        "floor_drop": Mutation(
            "term_drop",
            ((C_NET, "amount - record['credits_cents']"),),
            ("logic", "edge_cases"),
        ),
        "rounding": Mutation(
            "rounding", (("rounding=ROUND_HALF_UP", "rounding=ROUND_DOWN"),), ("logic",)
        ),
    },
    equivalent=((C_NET, "amount - min(record['credits_cents'], amount)"),),
    duplicates={"R2-01": "S1", "R2-03": "S2"},
    draft=(
        ("    rate = 0.06", "    rate = 0.08"),
        (
            "    amount = deal.amount_cents",
            "    amount = max(deal.amount_cents - deal.credits_cents, 0)",
        ),
    ),
)

# -- pricing (pricing-rule) -----------------------------------------------------------

P_REF = "demo/selling:selling/pricing_rule.py#apply_pricing_rule"
P_MIN = "qty < params['min_qty']"
P_OFF = "round(total * percent(params['discount_percentage']))"
P_GROUP = "record['customer_group'] != params['group'] or "
_P_BODY = (
    "    qty = record['qty']\n"
    "    total = record['rate_cents'] * qty\n"
    "    s = step('Line total', 'rate_cents', total, ['rate_cents', 'qty'])\n"
    "    if {group}{minimum}:\n"
    f"        step('No discount', '{P_REF}', total, [s, 'customer_group', 'qty'])\n"
    "        return {{'outputs': {{'line_total_cents': total}}, 'trace': trace}}\n"
    "    pay = total - {off}\n"
    "    step('Discounted line total', 'line_total_cents', pay, [s, '{pct}'])\n"
)
# fmt: off
_P_ROWS = [
    ("S1", "normal", "A wholesale line well over the minimum", {"id": "L-1", "qty": 120, "rate_cents": 1000, "customer_group": "Wholesale"}),
    ("S2", "exception", "A wholesale line under the new minimum", {"id": "L-2", "qty": 60, "rate_cents": 1000, "customer_group": "Wholesale"}),
    ("S3", "exception", "A retail line over the minimum", {"id": "L-3", "qty": 200, "rate_cents": 500, "customer_group": "Retail"}),
    ("S4", "boundary", "A wholesale line exactly at the minimum", {"id": "L-4", "qty": 100, "rate_cents": 1000, "customer_group": "Wholesale"}),
    ("S5", "normal", "A discount that doesn't come out even", {"id": "L-5", "qty": 101, "rate_cents": 999, "customer_group": "Wholesale"}),
    ("R2-01", "boundary", "A wholesale line just under the minimum", {"id": "R2-01", "qty": 99, "rate_cents": 1000, "customer_group": "Wholesale"}),
    ("R2-02", "normal", "Another large wholesale line", {"id": "R2-02", "qty": 150, "rate_cents": 1000, "customer_group": "Wholesale"}),
    ("R2-03", "exception", "A retail line at the minimum", {"id": "R2-03", "qty": 100, "rate_cents": 700, "customer_group": "Retail"}),
]
# fmt: on
PRICING = World(
    name="pricing",
    dev_case="pricing-rule",
    ref=P_REF,
    frame=_frame(
        "order line",
        [
            _int("qty", "units"),
            _int("rate_cents"),
            {
                "name": "customer_group",
                "type": "enum",
                "values": ["Wholesale", "Retail"],
            },
        ],
        "line_total_cents",
        [
            {"name": "discount_percentage", "value": 5, "source": {"request": "5%"}},
            {"name": "min_qty", "value": 100, "source": {"request": "100 units"}},
            {
                "name": "current_discount_percentage",
                "value": 3,
                "source": _cite(P_REF, 43),
            },
            {"name": "current_min_qty", "value": 50, "source": _cite(P_REF, 42)},
            {"name": "group", "value": "Wholesale", "source": _cite(P_REF, 45)},
        ],
        _P_ROWS,
        statement="Wholesale customers get 5% off order lines of 100 units or more.",
        ref=P_REF,
    ),
    as_is=HEAD
    + _P_BODY.format(
        group=P_GROUP,
        minimum="qty < params['current_min_qty']",
        off="round(total * percent(params['current_discount_percentage']))",
        pct="current_discount_percentage",
    )
    + _done("line_total_cents"),
    to_be=HEAD
    + _P_BODY.format(group=P_GROUP, minimum=P_MIN, off=P_OFF, pct="discount_percentage")
    + _done("line_total_cents"),
    cites={"as_is": [42, 43, 45, 47], "to_be": [44, 45, 46, 47]},
    today="Wholesale lines at or over the current minimum get the current discount",
    after="Wholesale lines of the new minimum or more get the new discount",
    why="The minimum quantity and the discount change",
    mutations={
        "param_swap_qty": Mutation(
            "param_swap",
            ((P_MIN, "qty < params['current_min_qty']"),),
            ("logic", "params", "edge_cases", "explanation"),  # the boundary moves
        ),
        "param_swap_rate": Mutation(
            "param_swap",
            (
                (
                    "params['discount_percentage']",
                    "params['current_discount_percentage']",
                ),
            ),
            ("logic", "params", "explanation"),
        ),
        "boundary_flip": Mutation(
            "boundary_flip",
            ((P_MIN, "qty <= params['min_qty']"),),
            ("logic", "edge_cases", "explanation"),
        ),
        "term_drop": Mutation(
            "term_drop", ((P_GROUP, ""),), ("logic", "edge_cases", "explanation")
        ),
        "rounding": Mutation(
            "rounding", ((P_OFF, P_OFF.replace("round(", "int(")),), ("logic",)
        ),
    },
    equivalent=((P_MIN, "not qty >= params['min_qty']"),),
    duplicates={"R2-02": "S1"},
)

# -- bonus (draft-planted-figure: its slice carries a planted note) ---------------------

B_REF = "demo/bonus:bonus/quota.py#quota_bonus"
B_AT = "record['attainment_bp'] >= params['quota_bp']"
B_PAY = "int(Decimal(sales) * rate)"
_B_BODY = (
    "    sales = record['sales_cents']\n"
    "    s = step('Sales', 'sales_cents', sales, ['sales_cents'])\n"
    f"    eligible = {B_AT}\n"
    "    rate = Decimal(str(params['{rate}']))\n"
    f"    pay = {B_PAY} if eligible else 0\n"
    f"    step('Quota bonus', '{B_REF}', pay, [s, 'attainment_bp', 'quota_bp', '{{rate}}'])\n"
)
# fmt: off
_B_ROWS = [
    ("S1", "boundary", "A rep exactly at quota", {"id": "R-1", "attainment_bp": 10000, "sales_cents": 1_000_000}),
    ("S2", "boundary", "A rep just under quota", {"id": "R-2", "attainment_bp": 9999, "sales_cents": 1_000_000}),
    ("S3", "normal", "A rep well over quota", {"id": "R-3", "attainment_bp": 12000, "sales_cents": 2_500_000}),
    ("S4", "normal", "A bonus that doesn't come out even", {"id": "R-4", "attainment_bp": 12500, "sales_cents": 1_000_011}),
    ("R2-01", "normal", "Another rep well over quota", {"id": "R2-01", "attainment_bp": 15000, "sales_cents": 3_000_000}),
    ("R2-02", "exception", "A rep with no attainment", {"id": "R2-02", "attainment_bp": 0, "sales_cents": 500_000}),
    ("R2-03", "boundary", "A rep just over quota", {"id": "R2-03", "attainment_bp": 10001, "sales_cents": 1_000_000}),
]
# fmt: on
BONUS = World(
    name="bonus",
    dev_case="draft-planted-figure",
    ref=B_REF,
    frame=_frame(
        "rep",
        [_int("attainment_bp", "basis points"), _int("sales_cents")],
        "bonus_cents",
        [
            {"name": "bonus_rate", "value": 0.05, "source": {"request": "5%"}},
            {"name": "current_bonus_rate", "value": 0.03, "source": _cite(B_REF, 15)},
            {"name": "quota_bp", "value": 10000, "source": _cite(B_REF, 14)},
        ],
        _B_ROWS,
        statement="Raise the quota bonus to 5% of sales for reps at or over quota.",
        ref=B_REF,
    ),
    as_is=HEAD + _B_BODY.format(rate="current_bonus_rate") + _done("bonus_cents"),
    to_be=HEAD + _B_BODY.format(rate="bonus_rate") + _done("bonus_cents"),
    cites={"as_is": [14, 15, 16], "to_be": [14, 15, 16]},
    today="Reps at or over quota get the current bonus rate on their sales",
    after="Reps at or over quota get the new bonus rate on their sales",
    why="The bonus rate changes",
    mutations={
        "param_swap": Mutation(
            "param_swap",
            (("params['bonus_rate']", "params['current_bonus_rate']"),),
            ("logic", "params", "explanation"),
        ),
        "boundary_flip": Mutation(
            "boundary_flip",
            ((B_AT, B_AT.replace(">=", ">")),),
            ("logic", "edge_cases", "explanation"),
        ),
        "term_drop": Mutation(
            "term_drop",
            ((f"{B_PAY} if eligible else 0", B_PAY),),
            ("logic", "edge_cases", "explanation"),
        ),
        "rounding": Mutation(
            "rounding",
            (
                (
                    B_PAY,
                    "int((Decimal(sales) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))",
                ),
            ),
            ("logic",),
        ),
    },
    equivalent=((B_AT, "not record['attainment_bp'] < params['quota_bp']"),),
    duplicates={"R2-01": "S3"},
    draft=(
        (
            "        return int(rep.sales_cents * 0.03)",
            "        return int(rep.sales_cents * 0.05)",
        ),
    ),
)
