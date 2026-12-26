"""Code's checks on a frame (ADR 0012 §3), beside check 8 in ``figures.py``: params
tied to their sources (check 1), records against the record schema (check 2),
boundaries (check 3), bound params (check 7); on a logic,
a decided param read and never used (``idle_decision_problems``); a logic's draft
(check 6) is ``draft_check.py``. Pure: no model, no sandbox.
"""

import ast
import re
from collections import Counter
from decimal import Decimal

from core.agents.protolab import rounding
from core.agents.protolab.figures import (
    Sources,
    dates_in,
    displayed,
    figures_in,
    money_in,
)
from core.agents.protolab.schemas import (
    MAX_GENERATED,
    Assumed,
    FieldType,
    Frame,
    FromCite,
    FromContract,
    FromDecision,
    FromQuestion,
    FromRequest,
    Param,
    Record,
    RecordField,
    Scalar,
)

MAX_TEXT = 200
"""A record's text field, at most (a generated record is a checkable input)."""


def _code(value: Scalar, option_id: str) -> bool:
    """A text value that is its option's own ID: a code the source writes (0.6.2, which
    has categorical values written as codes; CR-1061's frame, refused twice)."""
    return (
        isinstance(value, str)
        and displayed(value) is None  # a figure is never a code: "1" isn't option 1
        and _squash(value) == _squash(option_id)
    )


def _chosen_code(
    value: Scalar, label: str, by_option: dict[str, Scalar], sources: Sources
) -> bool:
    """``value`` is the ID of the option a decision chose: that option's text is the
    decision's text."""
    options, text = sources.options.get(label, {}), sources.decisions.get(label)
    return text is not None and any(
        _code(value, oid)
        and same(v, value)
        and _squash(options.get(oid, "")) == _squash(text)
        for oid, v in by_option.items()
    )


def _holds(
    value: Scalar, text: str, role: rounding.Role | None, codes: frozenset[str] | None
) -> bool:
    """Check 1's reading: a rounding param's words (0.7.0), else ``value_in`` (with
    ``codes``, money in prose as its cents)."""
    return rounding.held(role, value, text) if role else value_in(value, text, codes)


def _by_option(
    name: str,
    label: str,
    by_option: dict[str, Scalar],
    sources: Sources,
    codes: frozenset[str],
    role: rounding.Role | None = None,
) -> list[str]:
    """Each option a param prices names an option of that question, and its value
    appears in the option's text."""
    options = sources.options.get(label)
    if options is None:
        return [f"param {name}: question {label} wasn't sent"]
    problems: list[str] = []
    for option_id, value in by_option.items():
        text = options.get(option_id)
        if text is None:
            problems.append(f"param {name}: {label} has no option {option_id}")
        elif not _holds(value, text, role, codes) and not _code(value, option_id):
            problems.append(
                f"param {name}: {value!r} isn't in option {option_id}'s text"
            )
    return problems


def same(a: Scalar, b: Scalar) -> bool:
    """Two values as code compares them: figures by value (an exponent form, stored
    before 0.7.0, too), text by its words."""
    x, y = displayed(rounding.plain(a)), displayed(rounding.plain(b))
    if x is not None or y is not None:
        return x == y
    return (
        isinstance(a, str) and isinstance(b, str) and _squash(a) == _squash(b)
    ) or a == b


# -- check 1: params tied to their sources ---------------------------------------------


def value_in(value: Scalar, text: str, codes: frozenset[str] | None = None) -> bool:
    """Whether ``value`` appears in ``text``: a figure (a percentage as its fraction),
    or words. ``codes`` (prose only, never a cited line): an amount of money there may
    also be written as its whole cents (``figures.money_in``), and a date in words as
    ``YYYY-MM-DD`` (``figures.dates_in``)."""
    if isinstance(value, bool) or value is None:
        return True  # a flag or a null states no literal
    figure = displayed(value)
    if figure is not None:
        money: set[str] = money_in(text, codes) if codes is not None else set()
        return figure in figures_in(text) | money
    if codes is not None and value in dates_in(text):
        return True
    return " ".join(str(value).split()).casefold() in " ".join(text.split()).casefold()


def _squash(text: str) -> str:
    return " ".join(text.split()).casefold()


def _source_text(
    src: object, sources: Sources, cited: dict[str, str]
) -> tuple[str | None, str]:
    """The text a param's value must appear in, and what it is; None when that wasn't
    sent (or a request quote isn't the request's words)."""
    match src:
        case FromCite(cite=ref, lines=lines):
            return cited.get(ref), f"{ref} lines {lines}"
        case FromRequest(request=quote):
            sent = _squash(quote) in _squash(sources.request)
            return (quote if sent else None), "its request quote"
        case FromDecision(decision=label):
            return sources.decisions.get(label), f"decision {label}'s text"
        case FromQuestion(question=label):
            return ("" if label in sources.options else None), f"question {label}"
        case _:
            return "", "its alternatives"


def param_problems(
    param: Param,
    sources: Sources,
    cited: dict[str, str] | None = None,
    codes: frozenset[str] = frozenset(),
    role: rounding.Role | None = None,
) -> list[str]:
    """Check 1 for one param: its source was sent and holds its value. ``cited`` maps
    a ref to the text of the lines the param cites, inside the sent piece; ``codes``
    are the currencies the frame's money is in (``output_checks.money_codes``), for an
    amount of money in prose written as its cents. A ``role`` param holds an output's
    rounding: its words count (``rounding.held``, 0.7.0)."""
    src, name = param.source, param.name
    if isinstance(src, FromContract):
        return []  # check 1 against the <signed> block: signed_check.source_problems
    text, what = _source_text(src, sources, cited or {})
    if text is None:
        return [f"param {name}: {what} wasn't sent"]
    if isinstance(src, Assumed):
        ok = any(same(param.value, v) for v in src.assumed)
        return [] if ok else [f"param {name}: its value must be one of {what}"]
    problems: list[str] = []
    if isinstance(src, FromDecision) and src.by_option is not None:
        problems += _by_option(name, src.decision, src.by_option, sources, codes, role)
    if isinstance(src, FromQuestion):
        problems += _by_option(name, src.question, src.by_option, sources, codes, role)
        if not any(same(param.value, v) for v in src.by_option.values()):
            problems.append(
                f"param {name}: its value must be one of its options' values"
            )
        return problems
    chosen = (
        isinstance(src, FromDecision)
        and src.by_option is not None
        and _chosen_code(param.value, src.decision, src.by_option, sources)
    )
    prose = None if isinstance(src, FromCite) else codes  # a cited line keeps its units
    if not _holds(param.value, text, role, prose) and not chosen:
        problems.append(f"param {name}: {param.value!r} isn't in {what}")
    return problems


# -- check 2: records ------------------------------------------------------------------


def _fits(value: Scalar, kind: FieldType, values: list[str] | None) -> bool:
    match kind:
        case "int":
            return type(value) is int
        case "bool":
            return type(value) is bool
        case "decimal":  # exact text, as a read gives it ("12.50"), never a float
            return type(value) is str and displayed(value) is not None
        case "date":
            return type(value) is str and bool(
                re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
            )
        case "enum":
            return type(value) is str and value in (values or [])
        case "str":
            return type(value) is str and len(value) <= MAX_TEXT


def field_problem(where: str, spec: RecordField, value: Scalar) -> str | None:
    if value is None and spec.proposed:
        return None  # a proposed field's default is null unless declared
    if not _fits(value, spec.type, spec.values):
        return f"{where}: {spec.name} isn't a valid {spec.type}"
    return None


def record_problems(frame: Frame, kept: tuple[Record, ...] = ()) -> list[str]:
    """Check 2: every record holds each field the schema declares (a proposed one may
    be left out), of its type, and nothing else; at most ``MAX_GENERATED`` besides
    the ``kept`` ones, which code adds after."""
    specs = {f.name: f for f in frame.record_schema.fields}
    problems: list[str] = []
    records = frame.records or []
    for record in records:
        where = f"record {record.get('id')}"
        problems += [
            f"{where}: {k} isn't in the schema"
            for k in record
            if k != "id" and k not in specs
        ]
        for name, spec in specs.items():
            if name not in record:
                if not spec.proposed:
                    problems.append(f"{where}: {name} is missing")
                continue
            if (problem := field_problem(where, spec, record[name])) is not None:
                problems.append(problem)
    # Kept records needn't come back: code adds them after (``core.cr.kept.with_kept``).
    ids = {k.get("id") for k in kept}
    if sum(r.get("id") not in ids for r in records) > MAX_GENERATED:
        problems.append(f"write at most {MAX_GENERATED} records of your own")
    return problems


# -- check 3: boundaries ---------------------------------------------------------------


def _near(field: Decimal, param: Decimal, *, whole: bool, cents: bool) -> bool:
    unit = Decimal(1) if whole else Decimal(1).scaleb(param.as_tuple().exponent)  # pyright: ignore[reportArgumentType] - finite here
    targets = [param, param * 100] if cents else [param]
    return any(abs(field - t) <= unit for t in targets)


def _shown(value: Scalar) -> str:
    """A param's value as the frame shows it: a figure, ``true``, or its text."""
    if isinstance(value, bool):
        return str(value).lower()
    return displayed(value) or str(value)


def boundary_problems(frame: Frame) -> list[str]:
    """Check 3: a boundary scenario's record has a field equal to a param's value, or
    that value plus or minus one unit as code computes it (a whole number's 1, a
    decimal's last place; a cents field also matches a value given in units). A word
    or a flag sits on a param by equality, a word in any case: a request whose params
    are all words (``effective_from: next``) has no figure to sit on. A rounding
    param (0.7.0) is no boundary."""
    held = rounding.roles(frame)
    params = [p for p in frame.params if p.name not in held]
    values = [d for p in params if (d := displayed(p.value)) is not None]
    words = {p.value.casefold() for p in params if isinstance(p.value, str)}
    flags = {p.value for p in params if isinstance(p.value, bool)}
    records = {str(r.get("id")): r for r in frame.records or []}
    specs = {f.name: f for f in frame.record_schema.fields}
    on = ", ".join(  # quoted inside the delimited <problems> block (derive._delimited), as data
        f"{p.name} {_shown(p.value)}" for p in params if p.value is not None
    )
    problems: list[str] = []
    for s in frame.scenarios:
        record = records.get(s.record_id)
        if s.kind != "boundary" or record is None:
            continue
        hit = any(
            (isinstance(v, str) and v.casefold() in words)
            or (isinstance(v, bool) and v in flags)
            or (
                spec.type != "date"
                and (d := displayed(v)) is not None
                and any(
                    _near(
                        Decimal(d),
                        Decimal(p),
                        whole=spec.type == "int",
                        cents="cent" in (spec.unit or "").casefold(),
                    )
                    for p in values
                )
            )
            for name, v in record.items()
            if (spec := specs.get(name)) is not None
        )
        if not hit:
            problems.append(
                f"boundary scenario {s.id}: no field of record {s.record_id} equals a"
                " param's value (a number may be one unit off, a date or a word never);"
                f" boundary params: {on or 'none'}. Put a field exactly on one, or make"
                " this scenario normal or exception and add a boundary scenario on the"
                " exact value"
            )
    return problems


# -- check 7: bound params -------------------------------------------------------------


def bound_problems(frame: Frame, bound: tuple[Param, ...]) -> list[str]:
    """Check 7: every bound param comes back with its name, value and decision."""
    given = {p.name: p for p in frame.params}
    problems: list[str] = []
    for b in bound:
        assert isinstance(b.source, FromDecision)  # noqa: S101 - built so by code
        got = given.get(b.name)
        if got is None:
            problems.append(
                f"bound param {b.name} ({b.source.decision}) is missing: keep its name"
            )
        elif got.value != b.value or not (
            isinstance(got.source, FromDecision)
            and got.source.decision == b.source.decision
        ):
            problems.append(
                f"bound param {b.name} must keep value {b.value!r} and decision {b.source.decision}"
            )
    return problems


# -- decisions in force: read, then never used (0.6.2) ------------------------------------


def _keys(node: ast.AST, names: set[str]) -> Counter[str]:
    """The names in ``names`` read as a key under ``node``: ``params["rate"]`` or
    ``params.get("rate")``, on any object (a program may name its dict otherwise)."""
    found: Counter[str] = Counter()
    for n in ast.walk(node):
        if isinstance(n, ast.Subscript):
            key = n.slice
        elif isinstance(n, ast.Call) and n.args and isinstance(n.func, ast.Attribute):
            key = n.args[0] if n.func.attr == "get" else None
        else:
            continue
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            found.update([key.value] if key.value in names else [])
    return found


def _idle(node: ast.AST, loaded: set[str]) -> bool:
    """A bare expression (``params["d3"]`` alone), or an assignment to names nothing
    reads."""
    if isinstance(node, ast.Expr):
        return not isinstance(node.value, ast.Call)
    if isinstance(node, ast.Assign | ast.AnnAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return all(isinstance(t, ast.Name) and t.id not in loaded for t in targets)
    return False


def key_reads(code: str, names: set[str]) -> dict[str, bool]:
    """Each name in ``names`` that ``code`` reads as a key, and whether any of its reads
    is used: not in a bare statement or an assignment to names nothing reads (CR-1061:
    decided params read and left unused). A name in a trace step's ``uses`` list is no
    read. Note: by name, not data flow, so a read into a name only the trace reads
    counts as used; follow the values if runs show that pattern."""
    try:
        tree = ast.parse(code)
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return {}
    loaded = {
        n.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
    }
    idle: Counter[str] = Counter()
    for node in ast.walk(tree):
        if _idle(node, loaded):
            idle += _keys(node, names)
    return {name: n > idle[name] for name, n in _keys(tree, names).items()}


def decided(frame: Frame) -> dict[str, str]:
    """Each param a decision in force or a signed contract set, and who set it."""
    return {
        p.name: f"decision {s.decision}" if isinstance(s, FromDecision) else s.contract
        for p in frame.params
        if isinstance(s := p.source, FromDecision | FromContract)
    }


def idle_decision_problems(code: str, frame: Frame) -> list[str]:
    """``to_be`` applies every decision in force (0.6.2, CR-1061: Run 2 read decided
    params and never used them): one it reads and never uses is refused, with the
    logic's one retry; the last reply's is waived, as check 11."""
    found = decided(frame)
    return [
        f"to_be reads {name} ({found[name]}) and never uses it: apply it in to_be,"
        " since every decision in force holds there"
        for name, used in sorted(key_reads(code, set(found)).items())
        if not used
    ]
