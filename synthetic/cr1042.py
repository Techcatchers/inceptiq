"""CR-1042's synthetic slice (ADR 0004 §8, PRD 07 §4): the comp policies, the deals the
readings run on, R-017's quarter, the boundary and exception examples (EX-2 is S9, a
credit posted after the payout), readings A-D with A marked as Finance's Forecast,
decision D-0142 and the glossary. Standard library only.

``python -m synthetic.cr1042 [--seed 1042] [--out synthetic/out/cr1042.json]``. The
output is byte-identical for a seed: every value below is fixed, and the seed only
names the run. All of it is synthetic: no real company, person or deal.
"""

import argparse
import json
from pathlib import Path

SEED = 1042
OUT = Path(__file__).resolve().parent / "out" / "cr1042.json"
SOURCE = "synthetic/cr1042.py"

POLICIES = [
    {"version": "v1", "effective_from": "2026-01-01", "rate_bp": 600},
    {"version": "v2", "effective_from": "2027-01-01", "rate_bp": 800},
]
R_017 = {"quota_cents": 25_000_000, "attained_before_cents": 0}
"""Rep R-017's Q1 2027: a $250,000 quota, nothing attained before these deals."""
R_031 = {"quota_cents": 50_000_000, "attained_before_cents": 0}
"""Rep R-031's Q1 2027: a $500,000 quota, so EX-2 stays under the threshold."""


def _deal(
    deal_id: str, booked: str, closed: str, cents: int, **extra: object
) -> dict[str, object]:
    return {
        "id": deal_id,
        "rep_id": "R-017",
        "booked_on": booked,
        "closed_on": closed,
        "amount_cents": cents,
        "amended_on": None,
        "amended_amount_cents": None,
        "credits": [],
    } | extra


def _scenario(
    deal: dict[str, object], quarter: dict[str, int] | None = None
) -> dict[str, object]:
    return {"deal": deal, "policies": POLICIES, "rep_quarter": quarter or R_017}


def _rules(**changes: object) -> dict[str, object]:
    """Reading A, with ``changes``."""
    return {
        "policy_by": "close",
        "amount": "original",
        "credits": "none",
        "threshold": "none",
        "threshold_bp": 10_000,
        "multiplier_bp": 15_000,
    } | changes


def _example(
    eid: str,
    kind: str,
    title: str,
    inputs: dict[str, object],
    exercises: list[str],
    readings: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "id": eid,
        "kind": kind,
        "title": title,
        "inputs": inputs,
        "readings": readings or [],
        "exercises": exercises,
        "source": SOURCE,
    }


def examples() -> list[dict[str, object]]:
    dl_4471 = _deal(
        "DL-4471",
        "2026-12-18",
        "2027-01-12",
        30_000_000,
        amended_on="2027-02-03",
        amended_amount_cents=22_500_000,
    )
    on_account = {
        "id": "CM-2207",
        "amount_cents": 5_000_000,
        "kind": "on_account",
        "tagged_to_deal": True,
    }
    dl_4502 = _deal(
        "DL-4502",
        "2027-01-06",
        "2027-01-20",
        30_000_000,
        rep_id="R-022",
        credits=[on_account],
    )
    oversized = {
        "id": "CM-2290",
        "amount_cents": 6_000_000,
        "kind": "applied",
        "tagged_to_deal": True,
    }
    late = {
        "id": "CM-2291",
        "amount_cents": 5_000_000,
        "kind": "on_account",
        "tagged_to_deal": True,
        "posted_on": "2027-05-06",
    }
    ex_2 = _deal(
        "EX-2", "2027-01-12", "2027-02-18", 30_000_000, rep_id="R-031", credits=[late]
    )
    return [
        _example(
            "DL-4471",
            "normal",
            "Booked in Q4, closed in Q1, amended in February",
            _scenario(dl_4471),
            ["comp.policy.by", "crm.deal.amendments"],
            [
                {
                    "id": "A",
                    "title": "Policy v2, original amount",
                    "note": "What the rep expected",
                    "rules": _rules(),
                    "forecast": True,
                },
                {
                    "id": "B",
                    "title": "Re-based on the amendment",
                    "note": "8% of the amended value",
                    "rules": _rules(amount="amended"),
                },
                {
                    "id": "D",
                    "title": "Old policy, by booking date",
                    "note": "What the comp model pays today",
                    "rules": _rules(policy_by="booking"),
                    "as_is": True,
                },
            ],
        ),
        _example(
            "DL-4502",
            "normal",
            "Closed in Q1, with a $50,000 on-account credit tagged to the deal",
            _scenario(dl_4502, {"quota_cents": 25_000_000, "attained_before_cents": 0}),
            ["finance.credits.reduce_basis", "finance.credits.on_account"],
            [
                {
                    "id": "C",
                    "title": "The credit reduces the basis",
                    "note": "DL-4502, net of its $50,000 credit",
                    "rules": _rules(credits="applied_and_tagged"),
                },
            ],
        ),
        _example(
            "DL-4520",
            "normal",
            "Booked and closed in Q1",
            _scenario(_deal("DL-4520", "2027-01-08", "2027-02-11", 30_000_000)),
            ["comp.policy.by"],
        ),
        _example(
            "BD-100",
            "boundary",
            "Exactly 100% of quota",
            _scenario(_deal("BD-100", "2027-01-10", "2027-03-02", 25_000_000)),
            ["comp.quota.threshold"],
        ),
        _example(
            "BD-101",
            "boundary",
            "101% of quota",
            _scenario(_deal("BD-101", "2027-01-10", "2027-03-03", 25_250_000)),
            ["comp.quota.threshold"],
        ),
        _example(
            "EX-1",
            "exception",
            "Credits larger than the deal",
            _scenario(
                _deal(
                    "EX-1", "2027-01-12", "2027-02-20", 5_000_000, credits=[oversized]
                )
            ),
            ["finance.credits.reduce_basis"],
        ),
        _example(
            "EX-2",
            "exception",
            "A credit posted after the payout",
            _scenario(ex_2, R_031) | {"paid_on": "2027-04-15"},
            ["finance.credits.reduce_basis", "finance.credits.on_account"],
        ),
    ]


DECISIONS = [
    {
        "id": "D-0142",
        "key": "finance.credits.reduce_basis",
        "scope": {},
        "value": "Customer credits applied to the invoice reduce the commission basis",
        "department": "Finance",
        "rules": {"credits": "applied"},
        "cr_id": "CR-0991",
        "decided_at": "2026-03-12T10:00:00+00:00",
    }
]
BUSINESS_USERS = [
    {"login": login, "departments": [{"name": department, "signs_off": True}]}
    for login, department in (
        ("cfo", "Finance"),
        ("cio", "IT"),
        ("comp", "Finance"),
        ("dev", "Engineering"),
        ("finance", "Finance"),
        ("hrlegal", "HR and Legal"),
        ("salesops", "Sales Ops"),
    )
]
"""The project's business users (ADR 0014): ``.env.example``'s sign-in logins, each
signing off for the department their old stakeholder role was in."""
GLOSSARY = {
    "closed deal": "A deal whose close date has passed and that is won",
    "close date": "The date a deal is won",
    "booking date": "The date a deal is booked",
    "customer credit": "A credit memo that reduces what a customer owes",
    "on-account credit": "A customer credit not yet applied to an invoice",
    "quota": "A rep's quarterly sales target",
    "amended deal": "A closed deal whose amount changed after its close date",
    "original amount": "A deal's amount on its close date",
    "amended amount": "A deal's amount after the changes made since its close date",
    "next quarter": "From 1 January 2027 (Q1 FY27)",
}


def build(seed: int = SEED) -> dict[str, object]:
    return {
        "seed": seed,
        "cr": "CR-1042",
        "examples": examples(),
        "decisions": DECISIONS,
        "glossary": GLOSSARY,
        "business_users": BUSINESS_USERS,
    }


def render(seed: int = SEED) -> str:
    return json.dumps(build(seed), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    out: Path = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(args.seed), encoding="utf-8")


if __name__ == "__main__":
    main()
