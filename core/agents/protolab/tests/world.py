"""A small commission world for PROTOLAB's tests (synthetic): one repo's function, one
open question, a frame that passes every check and logic whose code the real sandbox
accepts (no literal but 0, 1 and -1; a valid trace).

    INPUTS, SYSTEM, SLICE           what PROTOLAB reads
    frame(**changes) -> Frame       S1 claims nothing, S2 claims D2 (holds), S3 claims
                                    D2 on a deal with no credits (it can't hold)
    logic(to_be=TO_BE) -> Logic
"""

from typing import Any

from core.agents.protolab.inputs import Inputs, Piece, QuestionIn, SystemIn
from core.agents.protolab.schemas import Frame, Logic, SystemRef

REQUEST = "Pay 8% commission on closed deals, net of customer credits."
REF = "acme/comp:comp/commission.py#compute"
SLICE = Piece(
    ref=REF,
    path="comp/commission.py",
    start_line=10,
    lines=(
        "def compute(deal):",
        "    # today: the gross amount at the current rate",
        "    rate = 0.06",
        "    return round(deal.amount_cents * rate)",
    ),
)
RATE_LINE = 12
SYSTEM = SystemIn(
    SystemRef(id="code:acme/comp", label="acme/comp", kind="code", commit="a" * 40),
    (SLICE,),
)
QUESTION = QuestionIn(
    "D2",
    "Which amount does the rate apply to?",
    {"net": "Net of credits", "gross": "Gross amount"},
)
INPUTS = Inputs(request=REQUEST, card="{}", questions=(QUESTION,), systems=(SYSTEM,))
CENTS = "USD cents"


def frame_dict(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "record_schema": {
            "entity": "deal",
            "fields": [
                {"name": "amount_cents", "type": "int", "unit": CENTS},
                {"name": "credits_cents", "type": "int", "unit": CENTS},
            ],
        },
        "outputs": [{"name": "commission_cents", "type": "int", "unit": CENTS}],
        "params": [
            {"name": "rate", "value": 0.08, "source": {"request": "8%"}},
            {
                "name": "current_rate",
                "value": 0.06,
                "source": {"cite": REF, "lines": [RATE_LINE]},
            },
            {
                "name": "credit_basis",
                "value": "net",
                "source": {
                    "question": "D2",
                    "by_option": {"net": "net", "gross": "gross"},
                },
            },
        ],
        "records": [
            {"id": "DL-1", "amount_cents": 22_500_000, "credits_cents": 0},
            {"id": "DL-3", "amount_cents": 10_000_000, "credits_cents": 2_000_000},
        ],
        "scenarios": [
            {
                "id": "S1",
                "kind": "normal",
                "title": "A deal with no credits",
                "record_id": "DL-1",
                "exercises": [],
            },
            {
                "id": "S2",
                "kind": "exception",
                "title": "A deal with credits",
                "record_id": "DL-3",
                "exercises": ["D2"],
            },
            {
                "id": "S3",
                "kind": "normal",
                "title": "No credits to net",
                "record_id": "DL-1",
                "exercises": ["D2"],
            },
        ],
        "statement": "Pay 8% commission on closed deals, net of customer credits.",
        "cites": [REF],
    }
    return base | changes


def frame(**changes: Any) -> Frame:
    return Frame.model_validate(frame_dict(**changes))


_STEP = (
    "    trace = []\n"
    "    def step(label, node, value, uses):\n"
    "        trace.append({'step': len(trace) + 1, 'label': label, 'node': node,"
    " 'value': value, 'uses': uses})\n"
    "        return len(trace)\n"
)
_HEAD = "from decimal import Decimal, ROUND_HALF_UP\n\ndef run(record, params):\n"
AS_IS = (
    _HEAD + _STEP + "    amount = record['amount_cents']\n"
    "    s = step('Deal amount', 'amount_cents', amount, ['amount_cents'])\n"
    "    rate = Decimal(str(params['current_rate']))\n"
    "    pay = int((Decimal(amount) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))\n"
    f"    step('Commission at today\\'s rate', '{REF}', pay, [s, 'current_rate'])\n"
    "    return {'outputs': {'commission_cents': pay}, 'trace': trace}\n"
)
TO_BE = (
    _HEAD + _STEP + "    amount = record['amount_cents']\n"
    "    if params['credit_basis'] == 'net':\n"
    "        amount = max(amount - record['credits_cents'], 0)\n"
    "    s = step('Amount the rate applies to', 'amount_cents', amount,"
    " ['amount_cents', 'credits_cents', 'credit_basis'])\n"
    "    rate = Decimal(str(params['rate']))\n"
    "    pay = int((Decimal(amount) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))\n"
    "    step('Commission', 'commission_cents', pay, [s, 'rate'])\n"
    "    return {'outputs': {'commission_cents': pay}, 'trace': trace}\n"
)
PATCH = (
    "--- a/comp/commission.py\n"
    "+++ b/comp/commission.py\n"
    "@@ -12,2 +12,2 @@\n"
    " def compute(deal):\n"
    "-    rate = 0.06\n"
    "-    return round(deal.amount_cents * rate)\n"
    "+    rate = 0.08\n"
    "+    return round(max(deal.amount_cents - deal.credits_cents, 0) * rate)\n"
)
"""A code draft on SLICE that passes check 6 (lines 10 to 13; the rate to 8%)."""
GROSS_TO_BE = TO_BE.replace("== 'net'", "== 'never'")
"""A run that reads the request differently: gross, whatever the option."""


def logic_dict(to_be: str = TO_BE, **changes: Any) -> dict[str, Any]:
    cite = {"ref": REF, "lines": [RATE_LINE]}
    base: dict[str, Any] = {
        "system": SYSTEM.ref.id,
        "as_is": {"code": AS_IS, "cites": [{"ref": REF, "lines": [12, 13]}]},
        "to_be": {"code": to_be, "cites": [cite]},
        "change": {"needed": True, "why": "Pay on the net amount", "decisions": []},
        "draft": None,
        "today": [
            {"text": "Pays the current rate on the gross amount", "cites": [cite]}
        ],
        "after": [{"text": "Pays the new rate on the amount net of credits"}],
    }
    return base | changes


def logic(to_be: str = TO_BE, **changes: Any) -> Logic:
    return Logic.model_validate(logic_dict(to_be, **changes))
