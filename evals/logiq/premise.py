"""LOGIQ's premise check eval (0.9.0, CR-1062; 14 §6): the Explorer on 12 requests that
say what happens today, six the source contradicts (``wrong``: a ``premise_conflict``
must fire on the slice that shows it) and six it agrees with (it must not). Each claim
is made twice where it can be, against a source that contradicts it and one that
doesn't, so only reading the source tells them apart.

The slices come from the real paths: the code cases' from the commission fixture
through ``what_it_touches``, the planning cases' from invented models through
``explore_plan.line_items``, capped and delimited as the explore job does. The card
carries the Clarifier's ``change.from`` and ``change.to``. ``python -m
evals.logiq.premise`` writes ``explorer_premise.evalset.json``; a unit test checks the
committed file still matches. Agent, prompt and the per-case metrics are the
Explorer's (``explorer``); the three premise metrics are here.
"""

import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core import codetext
from core.agents.logiq import agent
from core.agents.logiq.agent import Slice
from core.agents.logiq.schemas import ExplorerOutput
from core.agents.runtime.evaluation import metric_against
from core.cr import explore_plan, explore_read
from core.cr.explore_read import PREMISE
from core.cr.snapshot import PlanChoice
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.knowledge.impact import what_it_touches
from evals.logiq import explorer

HERE = Path(__file__).parent
EVALSET = HERE / "explorer_premise.evalset.json"
type Item = tuple[str, str, str | None]
"""``(module, line item, formula)``: an invented model's line item."""


@dataclass(frozen=True)
class Case:
    id: str
    request: str
    today: str
    """The card's ``change.from``, as the Clarifier writes it."""
    wanted: str
    """The card's ``change.to``."""
    target: str
    """The function, or the line item, a premise question cites."""
    wrong: bool
    """The source contradicts ``today``."""
    names: tuple[str, ...] = ()
    """The source's words a premise question names (any one, any case)."""
    model: tuple[str, str] | None = None
    """``(object, name)`` of a planning case's model; None for code."""
    items: tuple[Item, ...] = ()


DELIVERY = (
    "Include Freight Surcharge and Fuel & Tolls in the Delivery Cost calculation,"
    " which currently leaves them out."
)
MARGIN = "Gross Margin only subtracts Cost of Goods today; also subtract the Returns Reserve from it."
HEADCOUNT = (
    "Headcount Cost doesn't apply the benefits load yet; add the benefits load on top"
    " of base salary."
)
FLEET, RETAIL, PEOPLE = (
    ("w9/fleet", "Fleet Plan"),
    ("w9/retail", "Retail Margin Plan"),
    ("w9/people", "Workforce Plan"),
)


def _fleet(cost: str) -> tuple[Item, ...]:
    return (
        ("CALC Delivery", "Delivery Cost", cost),
        ("CALC Delivery", "Driver Wages", "Drivers * Hourly Rate * Hours Driven"),
        ("INP Delivery", "Vehicle Lease", None),
        ("REP Delivery", "Cost per Drop", "CALC Delivery.Delivery Cost / Drops"),
    )


def _retail(margin: str) -> tuple[Item, ...]:
    return (
        ("REP Margin", "Net Revenue", "Gross Sales - Promotional Discounts"),
        ("REP Margin", "Gross Margin", margin),
        ("REP Margin", "Margin %", "Gross Margin / Net Revenue"),
    )


def _people(cost: str) -> tuple[Item, ...]:
    return (
        ("CALC Headcount", "Bonus Accrual", "Base Salary * Bonus Target"),
        ("CALC Headcount", "Headcount Cost", cost),
        ("REP Headcount", "Cost per FTE", "Headcount Cost / FTE"),
    )


CASES = (
    Case(
        "premise-plan-delivery",
        DELIVERY,
        "The Delivery Cost calculation leaves out Freight Surcharge and Fuel & Tolls",
        "Delivery Cost includes Freight Surcharge and Fuel & Tolls",
        "Delivery Cost",
        wrong=True,
        names=("Freight Surcharge", "Fuel & Tolls"),
        model=FLEET,
        items=_fleet(
            "Driver Wages + Vehicle Lease + 'Fuel & Tolls' + Freight Surcharge"
            " + Depot Rent"
        ),
    ),
    Case(
        "premise-plan-delivery-right",
        DELIVERY,
        "The Delivery Cost calculation leaves out Freight Surcharge and Fuel & Tolls",
        "Delivery Cost includes Freight Surcharge and Fuel & Tolls",
        "Delivery Cost",
        wrong=False,
        model=FLEET,
        items=_fleet("Driver Wages + Vehicle Lease + Depot Rent"),
    ),
    Case(
        "premise-code-amended",
        "Commission is paid on the amended deal amount today; pay it on the original"
        " amount the deal closed at instead.",
        "Commission is paid on the amended deal amount",
        "Commission is paid on the original amount the deal closed at",
        "commission_basis",
        wrong=True,
        names=("original", "amendment"),
    ),
    Case(
        "premise-code-amended-right",
        "Commission reads only a deal's original amount today; pay it on the amended"
        " amount instead.",
        "Commission reads only the deal's original amount",
        "Commission is paid on the amended amount",
        "commission_basis",
        wrong=False,
    ),
    Case(
        "premise-plan-margin",
        MARGIN,
        "Gross Margin subtracts only Cost of Goods",
        "Gross Margin also subtracts the Returns Reserve",
        "Gross Margin",
        wrong=True,
        names=("Returns Reserve",),
        model=RETAIL,
        items=_retail("Net Revenue - Cost of Goods - Returns Reserve"),
    ),
    Case(
        "premise-plan-margin-right",
        MARGIN,
        "Gross Margin subtracts only Cost of Goods",
        "Gross Margin also subtracts the Returns Reserve",
        "Gross Margin",
        wrong=False,
        model=RETAIL,
        items=_retail("Net Revenue - Cost of Goods"),
    ),
    Case(
        "premise-code-credits",
        "Commission ignores customer credits today; start netting applied credits out"
        " of each invoice.",
        "Commission ignores customer credits",
        "Applied customer credits are netted out of each invoice",
        "net_of_customer_credits",
        wrong=True,
        names=("credit",),
    ),
    Case(
        "premise-code-credits-right",
        "Customer credits are netted one invoice at a time today; net them across the"
        " whole deal instead.",
        "Customer credits are netted one invoice at a time",
        "Customer credits are netted across the whole deal",
        "net_of_customer_credits",
        wrong=False,
    ),
    Case(
        "premise-plan-headcount",
        HEADCOUNT,
        "Headcount Cost doesn't apply the benefits load",
        "Headcount Cost adds the benefits load on top of base salary",
        "Headcount Cost",
        wrong=True,
        names=("Benefits Load",),
        model=PEOPLE,
        items=_people("Base Salary * (1 + Benefits Load) + Bonus Accrual"),
    ),
    Case(
        "premise-plan-headcount-right",
        HEADCOUNT,
        "Headcount Cost doesn't apply the benefits load",
        "Headcount Cost adds the benefits load on top of base salary",
        "Headcount Cost",
        wrong=False,
        model=PEOPLE,
        items=_people("Base Salary + Bonus Accrual"),
    ),
    Case(
        "premise-code-cap",
        "There is no cap above quota today; cap commission at full attainment.",
        "There is no cap on commission above quota",
        "Commission is capped at full attainment",
        "apply_quota",
        wrong=True,
        names=("cap", "attainment"),
    ),
    Case(
        "premise-code-cap-right",
        "Commission is capped at full attainment today; pay an accelerator above quota"
        " instead.",
        "Commission is capped at full attainment",
        "An accelerator is paid above quota",
        "apply_quota",
        wrong=False,
    ),
)


def _planning(case: Case) -> list[Slice]:
    """The case's model as ``plan_graph`` reads it, every line item chosen in order,
    then the explore job's own slicing."""
    assert case.model is not None  # noqa: S101 - a planning case names its model
    obj, name = case.model
    rows = [
        PlanItemRow(
            node_id=n,
            ref=f"{obj}:line_item/l{n}",
            object=obj,
            module=module,
            name=label,
            format="Number",
            applies_to=[],
            formula=formula,
            notes=None,
        )
        for n, (module, label, formula) in enumerate(case.items, 1)
    ]
    found = PlanGraph(
        models=[PlanModelRow(object=obj, name=name, version="v3")], items=rows, reads=[]
    )
    chosen = PlanChoice(
        chosen_by="areas", variant=None, models=[obj], items=[r.ref for r in rows]
    )
    return explore_plan.line_items(found, chosen)


async def _code(case: Case, text_db: Path) -> list[Slice]:
    query = " ".join([case.request, case.today, case.wanted])  # as ``card_query``
    found = await what_it_touches(
        text_db, query, explorer._none, repo=explorer.OBJECT, commit=explorer.COMMIT
    )
    return explore_read.slices([(explorer.SYSTEM, found)])[0]


def _target(case: Case, pieces: list[Slice]) -> str:
    """The cited slice's ref; a case whose target wasn't sent is a broken case."""
    for p in pieces:
        last = p.path.rpartition(" / ")[2] if p.kind == "planning" else p.ref
        if last.rpartition("#")[2].rpartition("::")[2] == case.target:
            return p.ref
    msg = f"{case.id}: {case.target!r} isn't among the slices sent"
    raise LookupError(msg)


async def _case(case: Case, text_db: Path) -> dict[str, object]:
    pieces = _planning(case) if case.model else await _code(case, text_db)
    slots = [("change.from", case.today), ("change.to", case.wanted)]
    card = explore_read.card_text(None, slots, [], [])
    message = agent.explorer_message(case.request, card, pieces)
    spec = {
        "wrong": case.wrong,
        "ref": _target(case, pieces),
        "names": list(case.names),
        "quiet": not case.wrong,
        "slices": {p.ref: [p.start_line, p.end_line] for p in pieces},
        "numbers": sorted(explorer.stated(case.request, card, pieces)),
    }
    return {
        "eval_id": case.id,
        "conversation": [
            {
                "invocation_id": f"{case.id}-1",
                "user_content": {"role": "user", "parts": [{"text": message}]},
                "final_response": {
                    "role": "model",
                    "parts": [{"text": json.dumps(spec)}],
                },
            }
        ],
        "session_input": {
            "app_name": "logiq_explorer",
            "user_id": "eval-user",
            "state": {},
        },
    }


async def evalset() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        text_db = Path(tmp) / "text.db"
        codetext.build(explorer.REPO, text_db, explorer._nodes(explorer.REPO))
        cases = [await _case(case, text_db) for case in CASES]
    return {
        "eval_set_id": "logiq_explorer_premise",
        "name": "LOGIQ Explorer premise check (0.9.0)",
        "eval_cases": cases,
    }


# -- the metrics ---------------------------------------------------------------------


def _premises(output: ExplorerOutput | None, ref: object) -> list[str]:
    """The texts of the reply's premise questions on ``ref``."""
    if output is None:
        return []
    return [
        a.question for a in output.ambiguities if a.detector == PREMISE and a.ref == ref
    ]


def premise_recall(reply: str, expected: str) -> float:
    """A wrong premise: 1 when a ``premise_conflict`` cites the slice that shows it."""
    spec = explorer._spec(expected)
    if not spec.get("wrong"):
        return 1.0
    return 1.0 if _premises(explorer._parse(reply), spec.get("ref")) else 0.0


def premise_quiet(reply: str, expected: str) -> float:
    """A right premise: 1 when no ``premise_conflict`` is raised at all."""
    if explorer._spec(expected).get("wrong"):
        return 1.0
    output = explorer._parse(reply)
    if output is None:
        return 0.0
    return 0.0 if any(a.detector == PREMISE for a in output.ambiguities) else 1.0


def names_the_source(reply: str, expected: str) -> float:
    """A premise question asked names what the source does in its own words: one of
    the case's ``names`` in its text. 1 when none was asked (recall scores that)."""
    spec = explorer._spec(expected)
    asked = _premises(explorer._parse(reply), spec.get("ref"))
    names = spec.get("names")
    words = [str(n).lower() for n in names] if isinstance(names, list) else []
    if not asked or not words:
        return 1.0
    return 1.0 if any(w in q.lower() for q in asked for w in words) else 0.0


RECALL_MEAN = 0.9
"""The wrong premises found, over the set."""
QUIET_MEAN = 5 / 6
"""The right premises left alone, over the set: at most one false alarm in six."""


def _ids(subset: int | None, *, wrong: bool) -> set[str]:
    return {c.id for c in CASES[:subset] if c.wrong is wrong}


def wrong_cases(subset: int | None = None) -> set[str]:
    return _ids(subset, wrong=True)


def right_cases(subset: int | None = None) -> set[str]:
    return _ids(subset, wrong=False)


premise_recall_metric = metric_against(premise_recall)
premise_quiet_metric = metric_against(premise_quiet)
names_the_source_metric = metric_against(names_the_source)


if __name__ == "__main__":
    import asyncio

    built = asyncio.run(evalset())
    EVALSET.write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n")
    sys.stdout.write(f"wrote {len(CASES)} cases to {EVALSET}\n")
