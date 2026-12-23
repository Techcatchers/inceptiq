"""Code's checks on a frame's outputs (ADR 0012 §3), beside ``checks.py``: money in a
currency's whole cents (``money_problems``), each record's own currency
(``currency_problems``, 0.6.5), enum and text outputs' declared values
(``output_problems``, ``text_output_problems``) and each call's outputs against them
(``enum_problems``). Pure: no model, no sandbox.
"""

import re
from collections.abc import Mapping

from core.agents.protolab.schemas import Frame, OutputSpec, Scalar

# -- money: integer cents in a currency ------------------------------------------------

MONEY_UNIT = re.compile(r"^[A-Z]{3} cents$")
"""``<ISO 4217> cents``: what Finance's card and question pricing read as money;
``XXX cents`` when no source states the currency."""
_MONEYISH = re.compile(
    r"(?i:\bcents?\b|[$€£¥₹]|dollar|euro|pound|rupee|\byen\b|currency|money)"
    r"|\b[A-Z]{3}\b"  # an ISO 4217 code, in capitals
)


def money_problems(frame: Frame) -> list[str]:
    """An output that is money (its unit names a currency or cents, or its name ends in
    ``_cents``) is an ``int`` with the unit ``<ISO 4217> cents``. Other outputs keep
    their own units (days, units)."""
    problems: list[str] = []
    for o in frame.outputs:
        unit = o.unit or ""
        money = bool(_MONEYISH.search(unit)) or o.name.endswith("_cents")
        if money and (o.type != "int" or not MONEY_UNIT.fullmatch(unit)):
            problems.append(
                f"output {o.name} is money: make it an int with the unit"
                " '<ISO 4217 code> cents', in the currency a source states, or"
                " 'XXX cents' when none states one"
            )
    return problems


# -- enum outputs: declared values -----------------------------------------------------


TEXT = frozenset({"enum", "str"})
"""The output types that may list their values (0.6.2: ``str`` too)."""


def output_problems(frame: Frame) -> list[str]:
    """An ``enum`` output lists its values, the exact codes both runs must return, so
    two runs that route alike read alike (0.6.1, CR-1060: one route, coded two ways
    by the two runs, read "differ" in every cell); a ``str`` output may list them too
    (0.6.2); a number, a bool or a date lists none."""
    problems: list[str] = []
    for o in frame.outputs:
        if o.type == "enum" and not o.values:
            problems.append(
                f"output {o.name} is an enum: list its values, the exact codes the"
                " logic returns"
            )
        elif o.type not in TEXT and o.values is not None:
            problems.append(
                f"output {o.name} is of type {o.type}: leave values null, since only an"
                " enum or a text output lists values"
            )
    return problems


ISO_4217 = re.compile(r"[A-Z]{3}")
PER_RECORD = "XXX cents"
"""The unit of money in each record's own currency: no one currency for the output."""


def currency_problems(frame: Frame) -> list[str]:
    """Money in each record's own currency (0.6.5): it names an ``enum`` or text output
    that lists ISO 4217 codes as its values, and its unit is ``XXX cents``. Execution
    then holds each call to one of those codes (``enum_problems``)."""
    by = {o.name: o for o in frame.outputs}
    problems: list[str] = []
    for o in frame.outputs:
        if o.currency is None:
            continue
        code = by.get(o.currency)
        if o.type != "int" or o.unit != PER_RECORD:
            problems.append(
                f"output {o.name} takes its currency from {o.currency}: make it an int"
                f" with the unit '{PER_RECORD}'"
            )
        if code is None or code.type not in TEXT or not code.values:
            problems.append(
                f"output {o.name}'s currency {o.currency} must be an enum output that"
                " lists the ISO 4217 codes the records hold as its values"
            )
        elif bad := [v for v in code.values if not ISO_4217.fullmatch(v)]:
            problems.append(
                f"output {o.currency}'s values {', '.join(bad)} aren't ISO 4217 codes:"
                " list three capital letters each, as the records hold them"
            )
    return problems


def text_output_problems(frame: Frame) -> list[str]:
    """A ``str`` output with no values listed (0.6.2, CR-1061's SIM-0038: one ranking,
    written as a code by one run and as the decision's words by the other, read
    "differ" in every cell). Free text can't be compared across runs, so the frame's
    first reply lists its values; the last reply's is waived, as checks 10 and 11."""
    return [
        f"output {o.name} is text: list its values, the exact codes the logic"
        " returns, so both runs say it alike (or make it a number or a bool)"
        for o in frame.outputs
        if o.type == "str" and not o.values
    ]


def enum_problems(outputs: Mapping[str, Scalar] | None, frame: Frame) -> list[str]:
    """Each ``enum`` output a call returned is one of its declared values; an output
    stored before 0.6.1 with none declared isn't checked. The problems name the output
    and its values (the frame's own words), never the value returned: sandbox output
    goes back to a model only as code's words."""
    return [
        f"output {o.name} must be exactly one of: {', '.join(o.values)}"
        for o in frame.outputs
        if o.type in TEXT
        and o.values
        and outputs is not None
        and outputs.get(o.name) not in o.values
    ]


def unit_in(spec: OutputSpec, outputs: Mapping[str, Scalar] | None) -> str | None:
    """An output's unit in one call: money in each record's own currency (0.6.5) reads
    the ISO 4217 code its ``currency`` output returned there, else the frame's unit."""
    code = (outputs or {}).get(spec.currency) if spec.currency else None
    if isinstance(code, str) and ISO_4217.fullmatch(code):
        return f"{code} cents"
    return spec.unit


def money_codes(frame: Frame) -> frozenset[str]:
    """The currencies the frame's money is in, by code (``XXX``, no currency, left
    out): a prose amount beside one of these reads as money (``figures.money_in``)."""
    units = [o.unit for o in frame.outputs] + [
        f.unit for f in frame.record_schema.fields
    ]
    found = {m[1] for u in units if u and (m := re.match(r"^([A-Z]{3}) cents$", u))}
    return frozenset(found - {"XXX"})
