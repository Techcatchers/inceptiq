"""A ``decimal`` output's rounding, by code (0.7.0, CR-1063's SIM-0048: outputs such as
``0.01825741858350553711523232609`` and ``0E-26`` stored as the logic returned them).
The frame names, per decimal output, the params that hold its places and its mode
(``OutputSpec.rounding``), so the rule is sourced as any param is: the request's words,
the cited code's own rounding, a signed contract, or assumed alternatives the guess
check sweeps. It is the rule the change asks for: the to-be returns full precision
and ``rounded`` quantizes each to-be call's outputs where the sandbox's results become
a cell's, under that call's params (the sweep's alternatives included). The as-is is
never rounded by it: it returns what today's code returns, that code's own rounding
included, so conformance compares today's real figures with the signed, rounded to-be.
Pure: no model, no sandbox.

No invented default (rule 7): a decimal output with no rule (a row stored before 0.7.0,
or a frame let through on its last reply) stays unrounded, its exponent form written
plainly (``0E-26`` is ``0``), and the frame's waived problems are its ``refusals``.
"""

import re
from collections.abc import Mapping
from decimal import (
    ROUND_CEILING,
    ROUND_DOWN,
    ROUND_FLOOR,
    ROUND_HALF_DOWN,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    ROUND_UP,
    Context,
    Decimal,
    InvalidOperation,
)
from typing import Literal

from core.agents.protolab.params import (
    Assumed,
    FromDecision,
    FromQuestion,
    Param,
    Rounding,
)
from core.agents.protolab.schemas import Frame, Scalar

MODES = {
    "half_up": ROUND_HALF_UP,
    "half_down": ROUND_HALF_DOWN,
    "half_even": ROUND_HALF_EVEN,
    "up": ROUND_UP,
    "down": ROUND_DOWN,
    "ceiling": ROUND_CEILING,
    "floor": ROUND_FLOOR,
}
"""The modes a mode param may hold: ``decimal``'s, by their plain names."""
MAX_PLACES = 12
NOISE = 10
"""Places past the rule's where a figure is first settled half-even (``rounded``):
``Decimal``'s last digit of 28 is noise, not a figure to round up or down from."""
MAX_DIGITS = 40
"""A figure above ``10**MAX_DIGITS`` isn't rounded (its places would mean nothing), and
an unrounded one whose exponent is beyond it either way keeps ``Decimal``'s own form:
written out, it would be a page of zeros. A tiny one is rounded like any other
(``1.23E-45`` at 2 places is ``0.00``). Note: no logic here produces one."""
type Role = Literal["places", "mode"]
type Rule = tuple[int, str]
"""``(places, mode)``."""

_SPELLED = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve",
)  # fmt: skip
_ROUND = r"\bround(?:ed|s|ing)?\s+"
"""Every prose reading is anchored to a rounding word ("rounded up", never "up")."""
_PLACES = (
    # round(x, 2), and a planning formula's ROUND(x, 0, NEAREST) (CR-1075)
    re.compile(r"\bround\s*\((?:[^()]|\([^()]*\))*?,\s*(\d+)\s*(?:,\s*\w+\s*)?\)"),
    # quantize(Decimal("0.01")): its quantum gives the places
    re.compile(r"\bquantize\s*\(\s*decimal\s*\(\s*['\"]?(1|0\.0*1)['\"]?\s*\)"),
    re.compile(
        rf"(?<![.\d])\b(\d+|{'|'.join(_SPELLED)})\s*(?:decimal\s+places?|dp)\b"
    ),  # "2 decimal places", "one decimal place", "2dp"
)
_PHRASES = {
    0: re.compile(
        r"\bwhole\s+(?:units?|numbers?)\b|\bnearest\s+(?:whole\s+)?unit\b"
        r"|\bround(?:ed|s|ing)?\s+(?:to|into)\s+(?:the\s+nearest\s+)?whole\b"
    ),  # "round to whole kilograms" (CR-1075's D6)
    2: re.compile(r"\b(?:to\s+the|nearest)\s+(?:cent|penny)\b"),
}
_NEAREST = _ROUND + r"(?:(?!up\b|down\b)\w+\s+){0,2}?to\s+the\s+nearest\b"
_CALL = r"\bround\s*\((?:[^()]|\([^()]*\))*?,\s*\d+\s*,\s*"
"""A rounding call's third part, its direction: ``ROUND(x, 0, NEAREST)``."""
""""Rounded to the nearest", never "rounded up (or down) to the nearest": a direction
named is that mode, not a half one."""
_MODES: dict[str, tuple[str, ...]] = {
    "half_up": (r"\bround_half_up\b", _ROUND + r"half[ -]up\b",
                r"\bhalf\s+away\s+from\s+zero\b", _NEAREST, _CALL + r"nearest\s*\)"),
    "half_down": (r"\bround_half_down\b", _ROUND + r"half[ -]down\b"),
    "half_even": (r"\bround_half_even\b", _ROUND + r"half[ -](?:to[ -])?even\b",
                  r"\bbanker'?s\s+rounding\b", _NEAREST, _CALL + r"nearest\s*\)"),
    "up": (r"\bround_up\b", _ROUND + r"up\b", _ROUND + r"away\s+from\s+zero\b",
           _CALL + r"up\s*\)"),
    "down": (r"\bround_down\b", _ROUND + r"down\b", _ROUND + r"towards?\s+zero\b",
             r"\btrunc\(", _CALL + r"down\s*\)"),
    "ceiling": (r"\bround_ceiling\b", r"\bceil(?:ing)?\(", _ROUND + r"up\b",
                _CALL + r"up\s*\)"),
    "floor": (r"\bround_floor\b", r"\bfloor\(", _ROUND + r"down\b",
              _CALL + r"down\s*\)"),
}  # fmt: skip
"""Check 1's reading of a rounding param, each anchored to a rounding construct: a
figure only in ``round(x, N)``, ``ROUND(x, N)``, ``ROUND(x, N, NEAREST)``,
``quantize(Decimal("0.01"))`` or "N decimal places"; the fixed phrases "whole units",
"round to whole <unit>" and "to the cent"; a call's direction read as its prose is
(``NEAREST`` half up or half even, ``UP`` up or ceiling, ``DOWN`` down or floor); a mode by its
code constant read exactly (``ROUND_UP`` is ``up``, never ``ceiling``), by
``floor(``/``ceil(``, or by prose after a rounding word ("rounded down" is ``down``
or ``floor``, "rounded to the nearest" ``half_up`` or ``half_even``). "From Q2",
"a floor of $500" and "the nearest warehouse" hold nothing."""


def roles(frame: Frame) -> dict[str, Role]:
    """Each param an output's rounding names, and what it holds (``problems`` refuses
    a param named for both)."""
    found: dict[str, Role] = {}
    for o in frame.outputs:
        if o.rounding is not None:
            found[o.rounding.places] = "places"
            found[o.rounding.mode] = "mode"
    return found


def _places_in(said: str) -> set[int]:
    call, quantum, written = _PLACES
    found = {int(m.group(1)) for m in call.finditer(said)}
    found |= {
        0 if q == "1" else len(q) - 2  # 0.01's quantum: 2 places
        for q in (m.group(1) for m in quantum.finditer(said))
    }
    found |= {
        int(w) if w.isdigit() else _SPELLED.index(w)
        for w in (m.group(1) for m in written.finditer(said))
    }
    return found | {n for n, p in _PHRASES.items() if p.search(said)}


def held(role: Role, value: Scalar, text: str) -> bool:
    """Check 1 for a rounding param: ``text`` (its request quote, decision, option or
    cited lines) states ``value`` in a rounding construct (``_MODES``)."""
    said = text.casefold()
    if role == "places":
        return type(value) is int and value in _places_in(said)
    patterns = _MODES.get(value, ()) if isinstance(value, str) else ()
    return any(re.search(p, said) for p in patterns)


def _valid(role: Role, value: Scalar) -> bool:
    if role == "places":
        return type(value) is int and 0 <= value <= MAX_PLACES
    return isinstance(value, str) and value in MODES


def _values(param: Param) -> list[Scalar]:
    """Its value and every value the sweep may try for it."""
    src = param.source
    if isinstance(src, Assumed):
        return [param.value, *src.assumed]
    if isinstance(src, FromQuestion | FromDecision) and src.by_option:
        return [param.value, *src.by_option.values()]
    return [param.value]


def quanta(frame: Frame) -> set[str]:
    """Each rounding places param's quantum, its values and alternatives (2 is
    ``0.01``, 0 is ``1``): a number a draft may write to apply the rounding."""
    named = roles(frame)
    return {
        format(Decimal(1).scaleb(-v), "f")
        for p in frame.params
        if named.get(p.name) == "places"
        for v in _values(p)
        if type(v) is int and 0 <= v <= MAX_PLACES
    }


def problems(frame: Frame) -> list[str]:
    """Every ``decimal`` output has a rounding whose params exist and hold a whole
    number of places from 0 to ``MAX_PLACES`` and one of ``MODES``, alternatives
    included; no other output has one. The frame's one retry; waived on its last."""
    params = {p.name: p for p in frame.params}
    modes = ", ".join(MODES)
    named_as: dict[str, set[str]] = {}
    for o in frame.outputs:
        if o.rounding is not None:
            named_as.setdefault(o.rounding.places, set()).add("places")
            named_as.setdefault(o.rounding.mode, set()).add("mode")
    found = [
        f"param {name} is named as both places and mode: give each its own param"
        for name, used in named_as.items()
        if len(used) > 1
    ]
    for o in frame.outputs:
        if o.type != "decimal":
            if o.rounding is not None:
                found.append(
                    f"output {o.name} is of type {o.type}: leave rounding null"
                )
            continue
        if o.rounding is None:
            found.append(
                f"output {o.name} is a decimal: give its rounding, the params holding"
                f" its decimal places and its rounding mode ({modes}), each sourced:"
                " the request's rule, the cited code's own rounding, or assumed"
            )
            continue
        named: tuple[tuple[Role, str], ...] = (
            ("places", o.rounding.places),
            ("mode", o.rounding.mode),
        )
        for role, name in named:
            param = params.get(name)
            if param is None:
                found.append(f"output {o.name}'s rounding names {name}: no such param")
            elif not all(_valid(role, v) for v in _values(param)):
                want = f"0 to {MAX_PLACES}" if role == "places" else f"one of {modes}"
                found.append(
                    f"param {name} is output {o.name}'s {role}: each of its values"
                    f" must be {want}"
                )
    return found


def waived(frame: Frame | None) -> str | None:
    """A frame's rounding problems as its refusals' text (``derive.refusals`` splits it
    on ``; ``), or None: what a frame let through on its last reply keeps visible to
    admins. A Keep's re-run carries its row's refusals as stored (``reuse.rerun``), so a
    row from before 0.7.0 never gains one."""
    return "; ".join(problems(frame)) or None if frame is not None else None


def _sound(frame: Frame, rounding: Rounding) -> bool:
    """Both params exist and every value the sweep may give them is valid: a waived
    frame's rule with one bad alternative rounds no call, so the to-be and its sweep
    never compare a rounded figure with an unrounded one."""
    params = {p.name: p for p in frame.params}
    named: tuple[tuple[Role, str], ...] = (
        ("places", rounding.places),
        ("mode", rounding.mode),
    )
    return all(
        name in params and all(_valid(role, v) for v in _values(params[name]))
        for role, name in named
    )


def rules(frame: Frame, params: Mapping[str, object]) -> dict[str, Rule | None]:
    """Each ``decimal`` output's rule under one call's ``params``; None where the frame
    gives none or its params don't hold a valid one (a waived frame)."""
    found: dict[str, Rule | None] = {}
    for o in frame.outputs:
        if o.type != "decimal":
            continue
        rule = None
        if o.rounding is not None and _sound(frame, o.rounding):
            places, mode = params.get(o.rounding.places), params.get(o.rounding.mode)
            if type(places) is int and 0 <= places <= MAX_PLACES and mode in MODES:
                rule = (places, str(mode))
        found[o.name] = rule
    return found


def unrounded(frame: Frame) -> dict[str, None]:
    """Each ``decimal`` output with no rule: an as-is call's, which returns exactly
    what today's code returns (only an exponent form written plainly)."""
    return {o.name: None for o in frame.outputs if o.type == "decimal"}


_SAID = {
    "half_up": "half up",
    "half_down": "half down",
    "half_even": "half to even",
    "up": "away from zero",
    "down": "toward zero",
    "ceiling": "up",
    "floor": "down",
}


def described(rule: Rule) -> str:
    """A rule in code's words, for a trace's output: "Rounded down to 1 decimal
    place"."""
    places, mode = rule
    to = "a whole number" if places == 0 else f"{places} decimal place"
    return f"Rounded {_SAID[mode]} to {to}{'s' if places > 1 else ''}"


def _plain(d: Decimal, *, quantized: bool) -> str:
    """``d`` as text with no exponent; zero unsigned. Quantized, every place it holds
    is written (``0E-7`` at 7 places is ``0.0000000``). Unrounded, a figure without an
    exponent keeps ``str``'s text, trailing zeros too, as stored before 0.7.0, and one
    with an exponent drops its trailing zeros (``0E-26`` is ``0``)."""
    if d.is_zero():
        d = d.copy_abs()
    text = str(d)
    if abs(d.adjusted()) > MAX_DIGITS or not (quantized or "E" in text):
        return text
    text = format(d, "f")
    if quantized or "." not in text:
        return text
    return text.rstrip("0").rstrip(".")


def rounded(value: Scalar | Decimal, rule: Rule | None) -> Scalar:
    """One decimal output: quantized by ``rule`` and written plainly (``-0.001`` at 2
    places ``ceiling`` is ``0.00``), or only written plainly with no rule. Text that
    isn't a finite number comes back as it came."""
    if value is None or isinstance(value, bool):
        return value
    try:
        d = Decimal(value.strip() if isinstance(value, str) else str(value))
    except InvalidOperation:
        return value if not isinstance(value, Decimal) else str(value)
    if not d.is_finite():
        return value if not isinstance(value, Decimal) else str(value)
    if rule is None or d.adjusted() > MAX_DIGITS:
        return _plain(d, quantized=False)
    places, mode = rule
    context = Context(prec=max(d.adjusted(), 0) + places + NOISE + 2)
    # Note: noise below NOISE places past the rule's is settled half-even first,
    # so 1/3*3 (0.99…9) reads 1.0 rounded down; a true figure that fine (0.99999999999
    # at 1 place, down) reads 1.0 too. The upgrade is exact arithmetic in the logic.
    d = d.quantize(Decimal(1).scaleb(-places - NOISE), ROUND_HALF_EVEN, context)
    d = d.quantize(Decimal(1).scaleb(-places), rounding=MODES[mode], context=context)
    return _plain(d, quantized=True)


def plain(value: Scalar) -> Scalar:
    """A figure written in exponent form (``"0E-26"``, from a row stored before 0.7.0)
    as plain text, so it compares by value (``checks.same``); anything else as is."""
    if not isinstance(value, str) or "e" not in value.casefold():
        return value
    return rounded(value, None)
