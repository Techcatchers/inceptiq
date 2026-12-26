"""Check 8, the figure check (ADR 0012 §3): the model states no figure of its own.
Every number, and every number word, in what PROTOLAB writes for people (the frame's
statement, scenario titles, ``sets``, units, the entity and enum values, proposed
objects' names, targets, defaults and reasons; a logic's change reason and its today
and after lines; trace labels) is a param's value as displayed or appears in the
request or a decision's text. Code converts units: ``8%`` holds ``0.08``. Signs count:
``-500`` isn't 500. Pure."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from core.agents.number_words import words
from core.agents.protolab.schemas import Frame, Scalar

NUMBER = re.compile(r"(?:(?<![\w.,])-)?\d+(?:[.,]\d+)*")
"""A figure as text shows it: 8, 2027, 300,000, 1.5, -500. A hyphen after a letter or
digit (``2026-11``, ``5-10``) is a dash, not a sign."""
PERCENT = re.compile(r"((?:(?<![\w.,])-)?\d+(?:\.\d+)?)\s*(?:%|\bper\s?cent\b)", re.I)
"""A percentage: ``8%``, ``8 percent``, ``8 per cent``."""


@dataclass(frozen=True)
class Sources:
    """What the model may take a figure from."""

    request: str
    decisions: Mapping[str, str] = field(default_factory=dict[str, str])
    """Each decision in force: its label and its text."""
    options: Mapping[str, Mapping[str, str]] = field(
        default_factory=dict[str, Mapping[str, str]]
    )
    """Each question's label (open, or a decision's), then its options' IDs and texts."""
    signed: tuple[Scalar, ...] = ()
    """The ``<signed>`` blocks' param values (ADR 0015 §4): sent facts of a signed
    contract, so a frame or a line may restate one ("from 8% to 10%")."""


def _canonical(figure: str) -> str | None:
    """``300,000`` and ``300000.0`` as one: thousands commas dropped, trailing zeros
    trimmed; any other comma reads as a decimal point. None for ``1.2.3``."""
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", figure):
        figure = figure.replace(",", "")
    try:
        return format(Decimal(figure.replace(",", ".")).normalize(), "f")
    except InvalidOperation:
        return None


def figures(text: str) -> set[str]:
    return {c for f in NUMBER.findall(text) if (c := _canonical(f)) is not None}


HANDLE = re.compile(r"[A-Z]{1,3}\d?-?\d{1,3}")
"""A scenario's handle: ``S07``, ``R2-03``, ``CS2``, ``I-01``."""
SYMBOL_MONEY = re.compile(r"(-?)\s?[$€£¥₹]\s?(-?\d+(?:[.,]\d+)*)")
"""An amount after a currency symbol, its sign kept: ``$50,000``, ``-€12.50``."""


def _cents(figure: str, negative: bool) -> str | None:
    """An amount as the whole cents money is everywhere here; None when it isn't one."""
    value = _canonical(figure)
    cents = None if value is None else Decimal(value) * (-100 if negative else 100)
    if cents is None or cents != cents.to_integral_value():
        return None
    return format(cents.normalize(), "f")


def money_in(text: str, codes: frozenset[str]) -> set[str]:
    """Each amount of money prose states, as its whole cents (0.6.4, ``signed-
    adversarial``: a cap the frame kept in dollars left every run a times-100 the
    sandbox lint refuses): after a currency symbol, or beside one of ``codes``, the
    currencies the frame's money is in (``50,000 EUR``, ``EUR 50,000``), so a capital
    word that is no such currency (``NET 30``, ``AND 100``) never reads as money. Prose
    only: a cited line keeps its own units."""
    found = [(m[2], bool(m[1])) for m in SYMBOL_MONEY.finditer(text)]
    amount = r"(-?\d+(?:[.,]\d+)*)"
    for code in codes:
        pattern = rf"\b{code}\s?{amount}|{amount}\s?{code}\b"
        found += [(m[1] or m[2], False) for m in re.finditer(pattern, text)]
    return {c for figure, neg in found if figure and (c := _cents(figure, neg))}


_MONTHS = [
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
]
_MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_WORDED_DATE = re.compile(
    rf"\b(?:{_DAY}\s+(?:of\s+)?{_MONTH}|{_MONTH}\s+{_DAY}),?\s+(\d{{4}})\b", re.I
)
"""A day with its month in words: ``1 January 2027``, ``Jan 1st, 2027``."""


def dates_in(text: str) -> set[str]:
    """Each day prose states with its month in words, as the ``YYYY-MM-DD`` a record's
    date holds. Never one all in digits: ``01/02/2027`` is two days, by country."""
    found: set[str] = set()
    for m in _WORDED_DATE.finditer(text):
        day, month = (m[1], m[2]) if m[1] else (m[4], m[3])
        try:
            on = date(int(m[5]), _MONTHS.index(month[:3].lower()) + 1, int(day))
        except ValueError:  # 31 February
            continue
        found.add(on.isoformat())
    return found


def figures_in(text: str) -> set[str]:
    """``figures``, plus each percentage as the fraction code reads it: ``8%`` → 0.08."""
    fractions = {
        format((Decimal(n) / 100).normalize(), "f") for n in PERCENT.findall(text)
    }
    return figures(text) | fractions


def stated(text: str) -> set[str]:
    """Every figure and number word ``text`` states."""
    return figures(text) | words(text)


def displayed(value: Scalar) -> str | None:
    """A param value as a figure, sign kept, or None when it isn't one (text, a flag,
    null)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return _canonical(repr(value))  # repr: 0.08, and 1e-05 as Decimal reads it
    text = value.strip()
    return _canonical(text) if NUMBER.fullmatch(text) else None


def _percents(text: str) -> dict[str, str]:
    """Each percentage's figure, as ``"8%"``, with the fraction code reads (0.08)."""
    found: dict[str, str] = {}
    for n in PERCENT.findall(text):
        if (figure := _canonical(n)) is not None:
            found[f"{figure}%"] = format((Decimal(figure) / 100).normalize(), "f")
    return found


def allowed_from(values: Iterable[Scalar], sources: Sources) -> set[str]:
    """What may be stated: the request's and the decisions' figures, percentages and
    number words, and ``values`` (the params') and the signed params' as displayed."""
    allowed = stated(sources.request) | set(_percents(sources.request))
    for text in sources.decisions.values():
        allowed |= stated(text) | set(_percents(text))
    shown = [*values, *sources.signed]
    return allowed | {f for v in shown if (f := displayed(v)) is not None}


def allowed_figures(frame: Frame, sources: Sources) -> set[str]:
    """``allowed_from`` the frame's params."""
    return allowed_from((p.value for p in frame.params), sources)


_HALF_MODE = re.compile(r"\bhalf[\s-]+(?:up|down|even)\b", re.I)
"""A rounding mode in words ("rounded half up"): it has a code (0.7.0)."""


def word_problem(where: str, word: str, text: str = "") -> str:
    """Check 8's refusal of a number word, saying what to write instead."""
    if word == "half" and _HALF_MODE.search(text):
        return (
            f"{where}: remove the number word 'half': name a rounding mode by its code"
            " as a param holds it (half_up), or write the value as a param shows it"
        )
    if word == "one":
        return (
            f"{where}: remove the number word 'one': write 'a', 'each' or 'the' instead"
            " ('a record', 'each item'), or write the value as a param shows it"
        )
    return f"{where}: remove the number word '{word}', or write the value as a param shows it"


def refused(text: str, allowed: set[str]) -> tuple[list[str], list[str]]:
    """The figures and the number words check 8 refuses in one model-written text. A
    percentage is the request's or a decision's own (``8%``), or a param's value as a
    percent (0.08 as ``8 percent``): "0.08 percent" states a figure 100 times off."""
    percents = _percents(text)
    wrong = {
        p.removesuffix("%")
        for p, frac in percents.items()
        if p not in allowed and frac not in allowed
    }
    plain = figures(PERCENT.sub(" ", text))
    return sorted((plain - allowed) | wrong), sorted(words(text) - allowed)


def figures_problems(
    where: str, text: str, allowed: set[str], *, number_words: bool = True
) -> list[str]:
    """Check 8 on one model-written text (``refused``), each refusal saying what to
    write instead. ``number_words=False`` leaves the number words to the caller (a last
    reply's today or after line, ``accept.lines_dropped``)."""
    found, said = refused(text, allowed)
    # a param's own value written as a percent (a 3 the code divides by 100, as "3%"):
    # only a percent is refused while its figure is allowed. Say that, rather than "3
    # isn't a param", which no retry can act on (24 Nov, pricing-rule, 0.7.0)
    as_percent = [f for f in found if f in allowed]
    return (
        [
            f"{where}: {figure} isn't a param, in the request or in a decision:"
            " remove it, or write the value as a param shows it"
            for figure in found
            if figure not in as_percent
        ]
        + [
            f"{where}: {figure} alone may be stated, but {figure}% or {figure} percent"
            f" reads as the fraction {format((Decimal(figure) / 100).normalize(), 'f')},"
            f" which no param holds: write {figure} without % or percent, beside its"
            " param's name"
            for figure in as_percent
        ]
        + [word_problem(where, word, text) for word in said if number_words]
    )


def figure_values(values: list[str] | None) -> list[str]:
    """An enum's or a text's values written as a figure (``1``, ``2.5``, ``-3``): check
    8 leaves them to ``frame_clean.digit_value_problems`` (0.6.3, CR-1061)."""
    return [v for v in values or [] if NUMBER.fullmatch(v.strip())]


def unnamed(text: str, names: Iterable[str]) -> str:
    """``text`` with each sent object's name or id taken out, longest first: a model's
    id (``…/ABCD12E3…``) or name (``… v3.4.1 June 2020 (2)``) is the system's, never a
    figure the frame wrote (CR-1075: 59 refusals on the digits of one model's id)."""
    for name in sorted({n for n in names if n}, key=len, reverse=True):
        text = text.replace(name, " ")
    return text


def _frame_places(
    frame: Frame, *, last: bool, names: Iterable[str] = ()
) -> list[tuple[str, str]]:
    schema = frame.record_schema
    sent = frozenset(names)
    places = [
        ("statement", frame.statement),
        ("the entity", unnamed(schema.entity, sent)),
    ]
    places += [
        (f"scenario {s.id}'s title", s.title)
        for s in frame.scenarios
        # the last reply's cleaned title: a handle such as S07, R2-03 or CS2, never an
        # id that could carry a figure ("over-50000")
        if not (last and s.title == s.id and HANDLE.fullmatch(s.id))
    ]
    places += [
        (f"scenario {s.id} sets {name}", str(value))
        for s in frame.scenarios
        for name, value in s.sets.items()
        if not isinstance(value, bool) and value is not None
    ]
    for f in [*schema.fields, *frame.outputs]:
        places.append((f"{f.name}'s unit", f.unit or ""))
    places += [
        (
            f"{f.name}'s values",  # a value may be a sent object's name (CR-1075's model)
            unnamed(
                " ".join(sorted(set(f.values or []) - set(figure_values(f.values)))),
                sent,
            ),
        )
        for f in [*schema.fields, *frame.outputs]
    ]
    for o in frame.proposed.objects() if frame.proposed else []:
        kind = type(o).__name__
        places.append((f"proposed {kind}'s why", o.why))
        for part in ("name", "target", "model", "module"):  # names are shown too
            if isinstance(text := getattr(o, part, None), str):
                # a new name is the frame's own; what it points at was sent
                said = text if part == "name" else unnamed(text, sent)
                places.append((f"proposed {kind}'s {part}", said))
        if (default := getattr(o, "default", None)) is not None:
            places.append((f"proposed {kind}'s default", str(default)))
        if (change := getattr(o, "change", None)) is not None:
            places.append((f"proposed {kind}'s change", str(change)))
    return places


def check_figures(
    frame: Frame, sources: Sources, *, last: bool = False, names: Iterable[str] = ()
) -> list[str]:
    """Check 8 on a frame: each figure or number word refused, with where it was. On
    the ``last`` reply a title that is its scenario's id (``frame_clean``'s) states no
    figure. ``names`` are the sent objects' names and ids: what a proposed object points
    at, and the record's entity, may hold them."""
    allowed = allowed_figures(frame, sources)
    return [
        p
        for where, text in _frame_places(frame, last=last, names=names)
        for p in figures_problems(where, text, allowed)
    ]
