"""A Clarifier reply for CR-1042, as a model might write it: the fake model's script."""

import json

from core.agents.logiq.schemas import ClarifierOutput

TEXT = "Pay 8% commission on closed deals, net of customer credits, from next quarter."


def _option(oid: str, text: str) -> dict[str, object]:
    return {"id": oid, "text": text}


def _fact(quote: str | None) -> dict[str, object]:
    return {"value": quote is not None, "quote": quote}


REPLY: dict[str, object] = {
    "change_type": "logic_change",
    "change_type_confidence": 0.86,
    "understood": "Commission becomes 8% of closed deals, net of customer credits.",
    "cant_tell": ["which date picks the policy", "whether amendments re-base a deal"],
    "slots": [
        {
            "slot": "change.to",
            "state": "filled",
            "value": "8% on closed deals",
            "quote": "Pay 8% commission on closed deals",
            "confidence": 0.9,
        },
        {
            "slot": "effective_from",
            "state": "vague",
            "value": "next quarter",
            "quote": "from next quarter",
            "confidence": 0.6,
        },
        {
            "slot": "constraints",
            "state": "missing",
            "value": None,
            "quote": None,
            "confidence": 0.8,
        },
    ],
    "facts": {
        "employee_pay": _fact("Pay 8% commission"),
        "financial_reporting": _fact("Pay 8% commission"),
        "customer_visible": _fact(None),
        "sensitive_attribute": _fact(None),
    },
    "ambiguities": [
        {
            "detector": "several_readings",
            "phrase": "closed deals ... from next quarter",
            "key": "comp.policy.by",
            "scope": {},
            "question": "Which date picks the commission policy for a deal: its booking"
            " date or its close date?",
            "why": "Deals booked before the quarter and closed after it pay differently.",
            "blocking": True,
            "decides": "rule",
            "options": [
                _option("close", "The close date"),
                _option("booking", "The booking date"),
            ],
        },
        {
            "detector": "several_readings",
            "phrase": "closed deals",
            "key": "crm.deal.amendments",
            "scope": {},
            "question": "Does an amendment after close re-base the deal?",
            "why": "An amended deal pays on a different amount.",
            "blocking": True,
            "decides": "rule",
            "options": [
                _option("amended", "Use the amended value"),
                _option("original", "Keep the original value"),
            ],
        },
        {
            "detector": "several_readings",
            "phrase": "net of customer credits",
            "key": "finance.credits.reduce_basis",
            "scope": {},
            "question": "Do customer credits reduce the commission basis?",
            "why": "Credits change the basis.",
            "blocking": True,
            "decides": "rule",
            "options": [
                _option("applied", "Yes, applied credits"),
                _option("none", "No"),
            ],
        },
        {
            "detector": "missing_slot",
            "phrase": "Pay 8% commission",
            "key": "comp.quota.threshold",
            "scope": {},
            "question": "What happens above quota: an accelerator or a cap?",
            "why": "Reps above quota are paid differently.",
            "blocking": True,
            "decides": "rule",
            "options": [
                _option("accelerator", "An accelerator"),
                _option("cap", "A cap"),
                _option("none", "Nothing changes"),
            ],
        },
    ],
}
JSON = json.dumps(REPLY)
assert ClarifierOutput.model_validate_json(JSON)
