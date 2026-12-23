"""The guess check (ADR 0012 §5, §12.9), by code: a param PROTOLAB assumed (nobody
decided it) is a guess when one of its other values changes an output beyond the noise
of the k runs; with two runs (``per_run``), when it changes an output materially in
every passing run against that run's own baseline (one passing run's change counts).
The CR's one PROTOLAB round (shared with the close call, §12.8) asks a blocking
question per guess, its options priced from the same sweep; after the round, a guess
left is "assumed, not decided" on the contract. Every figure here is a sandbox output,
compared by code.

``found`` is pure; ``check`` runs in the simulate job's finishing transaction.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.agents.protolab import pick
from core.agents.protolab.cells import number
from core.agents.protolab.checks import same
from core.agents.protolab.params import Assumed
from core.agents.protolab.schemas import Frame, OutputSpec, Scalar
from core.agents.protolab.structure import Guess
from core.cr import asking
from core.cr.bundle import label
from core.cr.options import GUESS_CHECK, PROTOLAB_ROUND
from core.cr.prototype.matrix import SweepRow, choices, guess_key
from core.cr.question_states import SETTLED, WAITING
from core.db import Session
from core.db.cr_rows import CrRow, QuestionRow
from core.db.repos import questions

BASE = "0"
"""The option the frame simulates (``matrix.choices``)."""


@dataclass(frozen=True)
class Change:
    """Where an assumed param's other value moved an output beyond the noise."""

    scenario: str
    system: str
    output: str
    base: Scalar
    """The system's picked run's figure at the assumed value."""
    option: str
    figure: Scalar
    """The system's picked run's figure at that option's value."""


@dataclass(frozen=True)
class Found:
    param: str
    choices: dict[str, Scalar]
    swept: bool
    """False when the sweep's cap left the param out: it can't be checked."""
    change: Change | None
    complete: bool
    """Every comparison had all k values on both sides: "changes nothing" holds."""


def _beyond(base: Sequence[Scalar], other: Sequence[Scalar]) -> bool:
    """Numbers: the two ranges across the runs don't overlap. Anything else: every run
    agrees on a value other than the base's strict majority (no majority is noise)."""
    nb = [n for v in base if (n := number(v)) is not None]
    no = [n for v in other if (n := number(v)) is not None]
    if len(nb) == len(base) and len(no) == len(other):
        return max(no) < min(nb) or min(no) > max(nb)
    (majority, votes), *_ = Counter(base).most_common(1)
    return votes * 2 > len(base) and len(set(other)) == 1 and other[0] != majority


def _change(
    rows: Sequence[SweepRow], k: int, picks: Mapping[str, int], order: Sequence[str]
) -> tuple[Change | None, bool]:
    """The first output an option moves (scenarios in the frame's order, then systems
    and outputs), and whether every comparison had all k values. A run that failed on
    either side leaves that comparison unchecked, never a change."""
    got: defaultdict[tuple[str, str, str, str], list[Scalar]] = defaultdict(list)
    at: dict[tuple[str, str, str, str], Scalar] = {}
    for r in rows:
        for name, value in (r["outputs"] or {}).items():
            where = (r["option"], r["scenario"], r["system"], name)
            got[where].append(value)
            if r["run"] == picks.get(r["system"], 0):
                at[where] = value
    rank = {s: i for i, s in enumerate(order)}
    complete = True
    for where in sorted(got, key=lambda w: (rank.get(w[1], len(rank)), w)):
        option, scenario, system, name = where
        if option == BASE:
            continue
        base = got.get((BASE, scenario, system, name), [])
        if len(base) < k or len(got[where]) < k:
            complete = False
        elif _beyond(base, got[where]):
            change = Change(
                scenario,
                system,
                name,
                at.get((BASE, *where[1:])),
                option,
                at.get(where),
            )
            return change, complete
    return None, complete and bool(got)


def _moved(a: Scalar, b: Scalar, spec: OutputSpec | None) -> bool:
    return not same(a, b) if spec is None else pick.differs(a, b, spec)


def _change_per_run(
    rows: Sequence[SweepRow],
    picks: Mapping[str, int],
    order: Sequence[str],
    specs: Mapping[str, OutputSpec],
) -> tuple[Change | None, bool]:
    """§12.9's rule: the first output an option moves materially in every run that
    ran both sides, each run against its own baseline. A run that ran one side only
    leaves "changes nothing" unproven; a failed run isn't a passing one."""
    got: defaultdict[tuple[str, str, str, str], dict[int, Scalar]] = defaultdict(dict)
    for r in rows:
        for name, value in (r["outputs"] or {}).items():
            got[(r["option"], r["scenario"], r["system"], name)][r["run"]] = value
    rank = {s: i for i, s in enumerate(order)}
    complete = True
    for where in sorted(got, key=lambda w: (rank.get(w[1], len(rank)), w)):
        option, scenario, system, name = where
        if option == BASE:
            continue
        base, alt = got.get((BASE, scenario, system, name), {}), got[where]
        complete = complete and base.keys() == alt.keys()
        both = base.keys() & alt.keys()
        if both and all(_moved(base[i], alt[i], specs.get(name)) for i in both):
            mine = picks.get(system, 0)
            mine = mine if mine in both else min(both)  # the picked run's, if it ran
            change = Change(
                scenario, system, name, base.get(mine), option, alt.get(mine)
            )
            return change, complete
    return None, complete and bool(got)


def found(
    frame: Frame,
    swept: Sequence[SweepRow],
    k: int,
    picks: Mapping[str, int],
    *,
    per_run: bool = False,
) -> list[Found]:
    """Each assumed param, with the first output one of its values moves, or none;
    the figures shown are each system's picked run's (``picks``). ``per_run``: two
    runs' rule (§12.9), in place of k = 3's range overlap."""
    order = [s.id for s in frame.scenarios]
    specs = {o.name: o for o in frame.outputs}
    out: list[Found] = []
    for p in frame.params:
        if not isinstance(p.source, Assumed):
            continue
        rows = [r for r in swept if r["question"] == guess_key(p.name)]
        change, complete = (
            _change_per_run(rows, picks, order, specs)
            if per_run
            else _change(rows, k, picks, order)
        )
        out.append(Found(p.name, choices(frame, p), bool(rows), change, complete))
    return out


def had_round(asked: Sequence[QuestionRow]) -> bool:
    """The CR's one PROTOLAB round is used: a guess or a close call was asked before
    (§12.8: one round covers both)."""
    return any(q.detector in PROTOLAB_ROUND for q in asked)


def guess_keys(
    frame: Frame,
    swept: Sequence[SweepRow],
    k: int,
    picks: Mapping[str, int],
    *,
    per_run: bool = False,
) -> list[str]:
    """The question keys the guess check may ask, for ``areas.resolve``."""
    every = found(frame, swept, k, picks, per_run=per_run)
    return [guess_key(f.param) for f in every if f.change]


def _text(value: Scalar) -> str:
    return "none" if value is None else str(value)


def _draft(f: Found, frame: Frame, cr_id: str) -> asking.Draft:
    assert f.change is not None  # noqa: S101 - only guesses are asked
    c, base = f.change, f.choices[BASE]
    spec = next((o for o in frame.outputs if o.name == c.output), None)
    unit = spec.unit if spec else None
    if spec is not None and spec.currency is not None:
        unit_text = " cents, in the record's own currency"  # never "XXX cents"
    else:
        unit_text = f" {unit}" if unit else ""
    return asking.Draft(
        key=guess_key(f.param),
        # the model named the param: its answer holds for this CR, never another's
        scope={"cr": cr_id},
        text=f"What should {f.param} be? Nobody decided it, so PROTOLAB assumed "
        f"{_text(base)}.",
        detector=GUESS_CHECK,
        why=f"On {c.scenario} in {c.system}, {c.output} is {_text(c.base)}{unit_text} "
        f"with {_text(base)} and {_text(c.figure)}{unit_text} with "
        f"{_text(f.choices[c.option])} (the run that sets the figures; every run moved "
        "the same way).",
        blocking=True,
        # ``value`` keeps the type: the answer binds it as the param (``inputs.decided``)
        options=[{"id": i, "text": _text(v), "value": v} for i, v in f.choices.items()],
        # a rule: its area's department decides (ADR 0014's seam), else the requester
        needs_authority=True,
    )


@dataclass(frozen=True)
class Checked:
    guessed: list[Guess]
    labels: dict[str, str]
    """``guess_key`` to the asked question's label, to price its options."""
    waits: bool = False
    """A guess question waits on someone: the CR goes back to ``awaiting_answers``."""
    settled: bool = False
    """A guess question reused a decision already in force: the CR's decisions moved,
    so ``loop.settle`` runs and PROTOLAB simulates again."""


def _status(f: Found) -> Guess:
    if f.swept and f.complete and f.change is None:
        return Guess(param=f.param, status="not_exercised")
    return Guess(param=f.param, status="unresolved")


async def check(  # noqa: PLR0913 - the check's inputs, by name
    session: Session,
    cr: CrRow,
    frame: Frame,
    swept: Sequence[SweepRow],
    k: int,
    picks: Mapping[str, int],
    *,
    per_run: bool = False,
) -> Checked:
    """Ask this round's guesses (none once the CR had its round) and say what each
    assumed param is: asked, unresolved (a guess after the round, or one the runs
    couldn't check) or not exercised."""
    every = found(frame, swept, k, picks, per_run=per_run)
    before = await questions.list_questions(session, cr.id)
    keys = {q.key for q in before}
    now = [] if had_round(before) else [f for f in every if f.change is not None]
    now = [f for f in now if guess_key(f.param) not in keys]  # another detector's key
    if now:
        await asking.ask(session, cr, [_draft(f, frame, cr.id) for f in now])
    rows = {
        q.key: q
        for q in await questions.list_questions(session, cr.id)
        if q.key not in keys and q.detector == GUESS_CHECK
    }
    guessed: list[Guess] = []
    labels: dict[str, str] = {}
    waits = settled = False
    for f in every:
        q = rows.get(guess_key(f.param))
        if q is None:
            guessed.append(_status(f))
            continue
        labels[q.key] = label(q)
        guessed.append(Guess(param=f.param, status="asked", question=label(q)))
        waits = waits or q.status in WAITING | {"routed"}
        settled = settled or q.status in SETTLED
    return Checked(guessed, labels, waits, settled)
