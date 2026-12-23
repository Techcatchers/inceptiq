"""``literals_cited`` (ADR 0012 §10): every param literal is in the case's own text, as
check 1 reads it. Moved out of ``metrics.py`` to keep it under the module cap."""

from core.agents.protolab import rounding
from core.agents.protolab.figures import displayed, figures_in, money_in
from core.agents.protolab.output_checks import money_codes
from core.agents.protolab.schemas import Assumed, Frame
from evals.protolab.cases import Case


def _prose(case: Case) -> str:
    """The case's prose: the request, every decision and question with its options."""
    inputs = case.read.inputs
    parts = [inputs.request]
    for d in inputs.decisions:
        parts += [d.text, *d.options.values()]
    for q in inputs.questions:
        parts += [q.text, *q.options.values()]
    return "\n".join(parts)


def _texts(case: Case) -> str:
    """Everything the case sent: its prose, every slice and formula, and each signed
    contract's param values (a ``{contract}`` param's literal is that contract's, ADR
    0015 §4)."""
    inputs = case.read.inputs
    parts = [_prose(case)]
    parts += [str(p.value) for s in inputs.signed for p in s.params]
    parts += [line for s in inputs.systems for p in s.pieces for line in p.lines]
    return "\n".join(parts)


def literals(case: Case, frame: Frame) -> float:
    """Every param literal (an assumed one aside) is in the case's own text, an amount
    of money in its prose also as its whole cents, as check 1 reads it (0.6.4); a
    rounding param's in its words too (0.7.0, ``rounding.held``)."""
    text = _texts(case)
    found = figures_in(text) | money_in(_prose(case), money_codes(frame))
    roles = rounding.roles(frame)
    for p in frame.params:
        if (
            isinstance(p.source, Assumed)
            or isinstance(p.value, bool)
            or p.value is None
        ):
            continue
        figure = displayed(p.value)
        hit = (
            figure in found
            if figure is not None
            else str(p.value).casefold() in text.casefold()
        )
        if (role := roles.get(p.name)) is not None:
            hit = rounding.held(role, p.value, text)
        if not hit:
            return 0.0
    return 1.0
