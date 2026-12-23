"""The close call becomes a question (ADR 0012 §12.8), by code: a system the two runs
read differently, with no clear winner, is asked of the business in the CR's one
PROTOLAB round (shared with the guess check, §5). Its options are each run's reading
(its ``after`` lines), priced from the two runs' sandbox figures
(``pricing.readings``); "Neither" is the question's free-text answer. An answer that
picks a run is the decision ``{run: <code hash>}`` (the option's ``rules``): it fixes
that system's pick with no model call (``reuse.py``), or, after a full re-run whose
runs hold other code, the run that reproduces the chosen figures. After the round, a
close call still open is left out of the contract, never asked again.

``draft``, ``chosen``, ``with_answers`` and ``reread`` are pure; ``check`` runs in the
simulate job's finishing transaction.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import JsonValue, TypeAdapter

from core.agents.protolab import pick
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Frame, Matrix, Outputs, Run
from core.cr import asking
from core.cr.bundle import Bundle
from core.cr.options import CLOSE_CALL, READING
from core.cr.question_states import IN_FORCE, SETTLED, WAITING
from core.db import Session
from core.db.cr_rows import CrRow, QuestionRow, SimulationRow
from core.db.repos import questions, simulations

MAX_NAMED = 5
"""Differing cases the question's ``why`` names; the rest are counted."""
_RUNS = TypeAdapter(list[Run])


def key(system: str) -> str:
    return f"{READING}{system}"


def unanswered(p: Pick) -> bool:
    """A close call nobody answered: open, or left out after the round."""
    return p.verdict == "close_call" and p.by != "answer"


def to_ask(p: Pick) -> bool:
    """A close call nobody answered, not left out, with no question yet."""
    return unanswered(p) and not p.left_out and p.question_id is None


def _reading(index: int, run: Run, system: str) -> JsonValue:
    """Run ``index``'s option: its ``after`` lines (check 8 passed), each after its
    condition, as the text later frames read once it is decided, "Run N's reading" as
    the UI's label, and its code hash for the system as the rule an answer stores. None
    when the run has no logic for it. Without the conditions, CR-1055's reading read
    "…a label beside Change… No currency label is shown. The row is left out of the
    view." three times over, each under a different condition."""
    rl = next((x for x in run.logic if x.logic.system == system), None)
    if rl is None:
        return None
    name = f"Run {index + 1}'s reading"
    return {
        "id": str(index + 1),
        "label": name,
        "text": " ".join(
            f"{line.when.rstrip(' ,.:')}: {line.text}" if line.when else line.text
            for line in rl.logic.after
        )
        or name,
        "rules": {"run": rl.code_hash},
    }


def draft(
    cr_id: str, p: Pick, frame: Frame, matrix: Matrix, runs: Sequence[Run]
) -> asking.Draft | None:
    """The close call's question; None when either run has no logic for the system (it
    can't be a close call then)."""
    found = pick.differing(runs[0], runs[1], p.system, frame.outputs)
    options = [_reading(i, r, p.system) for i, r in enumerate(runs)]
    if not found or None in options:
        return None
    label = next((s.label for s in matrix.systems if s.id == p.system), p.system)
    named = [s.id for s in frame.scenarios if s.id in found] or sorted(found)
    more = len(found) - len(named[:MAX_NAMED])
    cases = ", ".join(named[:MAX_NAMED]) + (f" and {more} more" if more else "")
    n = len(found)
    return asking.Draft(
        key=key(p.system),
        # the runs are this CR's: the answer holds for it alone, never another's
        scope={"cr": cr_id},
        text=f"The two runs read {label} differently on {n} "
        f"case{'s' if n != 1 else ''}. Which is right?",
        detector=CLOSE_CALL,
        why=f"They differ on {cases}. If neither is right, say how in your own words.",
        blocking=True,
        options=[o for o in options if o is not None],
        # a reading of the rules: its area's department decides, else the requester
        needs_authority=True,
    )


def chosen(bundle: Bundle, question: QuestionRow) -> str | None:
    """The code hash a close call's answer in force picked (its ``{run}`` rule); None
    for any other question, one not decided, or "Neither" (free text, a decision like
    any other)."""
    if question.detector != CLOSE_CALL:
        return None
    decision = bundle.decisions.get(question.decision_id or "")
    if decision is None or decision.status not in IN_FORCE or not decision.rules:
        return None
    run = decision.rules.get("run")
    return run if isinstance(run, str) else None


def answered(bundle: Bundle) -> dict[str, str]:
    """Each system whose close call was answered with a run: that run's code hash."""
    return {
        q.key.removeprefix(READING): found
        for q in bundle.questions
        if (found := chosen(bundle, q)) is not None
    }


def _holding(runs: Sequence[Run], system: str, code_hash: str | None) -> list[int]:
    return [
        i
        for i, run in enumerate(runs)
        for rl in run.logic
        if rl.logic.system == system and rl.code_hash == code_hash
    ]


def with_answers(
    picks: Sequence[Pick], runs: Sequence[Run], hashes: Mapping[str, str]
) -> list[Pick]:
    """Each close call whose answer picked a run (``hashes``: system to the chosen
    run's code hash for it, ``answered``) fixed to that run, ``by="answer"``; every
    other pick as it was. A hash no run holds any more changes nothing."""
    out: list[Pick] = []
    for p in picks:
        found = _holding(runs, p.system, hashes.get(p.system))
        if p.verdict != "close_call" or not found:
            out.append(p)
            continue
        out.append(_fixed(p, found[0]))
    return out


def _fixed(p: Pick, run: int, question_id: str | None = None) -> Pick:
    fixed = p.model_dump() | {"run": run, "by": "answer", "left_out": False}
    if question_id is not None:
        fixed["question_id"] = question_id
    return Pick.model_validate(fixed)


def _cases(frame: Frame) -> dict[str, str]:
    """Each scenario's case as code compares cases across frames: its record's values
    (the ID aside) and the proposed fields it sets, as canonical JSON."""
    records = {str(r.get("id")): r for r in frame.records}
    return {
        s.id: json.dumps(
            [
                {k: v for k, v in records.get(s.record_id, {}).items() if k != "id"},
                s.sets,
            ],
            sort_keys=True,
        )
        for s in frame.scenarios
    }


def _to_be(run: Run, system: str) -> dict[str, Outputs | None]:
    return {
        c.scenario: None if c.refused else c.to_be.outputs
        for c in run.cells
        if c.system == system
    }


def reread(
    asked: SimulationRow, code_hash: str, system: str, frame: Frame, runs: Sequence[Run]
) -> int | None:
    """The new run that reproduces the reading a person chose on ``asked`` (the
    simulation that asked): its to-be figures equal the chosen run's on every case the
    two runs differed on then that this frame holds too. None unless exactly one run
    does, or when no such case is left to compare."""
    if asked.frame is None:
        return None
    then, before = Frame.model_validate(asked.frame), _RUNS.validate_python(asked.runs)
    picked = _holding(before, system, code_hash)
    if len(before) != 2 or not picked:
        return None
    split = pick.differing(before[0], before[1], system, then.outputs)
    old, now = _cases(then), {v: k for k, v in _cases(frame).items()}
    pairs = [(s, now[old[s]]) for s in split if old.get(s) in now]
    if not pairs:
        return None
    want = _to_be(before[picked[0]], system)
    matching: list[int] = []
    for i, run in enumerate(runs):
        got = _to_be(run, system)
        if all(
            got.get(new) is not None
            and not pick.outputs_differ(want.get(was), got.get(new), frame.outputs)
            for was, new in pairs
        ):
            matching.append(i)
    return matching[0] if len(matching) == 1 else None


def _asked_on(question: QuestionRow) -> str | None:
    """The simulation that priced the question's options: the one that asked it."""
    for raw in question.options:
        priced = raw.get("priced") if isinstance(raw, dict) else None
        if isinstance(priced, dict) and isinstance(
            sid := priced.get("simulation_id"), str
        ):
            return sid
    return None


async def _answers(
    session: Session,
    picks: Sequence[Pick],
    frame: Frame,
    runs: Sequence[Run],
    hashes: Mapping[str, str],
    asked: Mapping[str, QuestionRow],
) -> list[Pick]:
    """Each close call a person answered with a run, fixed to it: by its code hash, or
    after a full re-run by the run that reproduces the chosen figures (``reread``);
    else left out as ``read_again``, never as "nobody decided"."""
    out: list[Pick] = []
    for p in with_answers(picks, runs, hashes):
        q, code = asked.get(key(p.system)), hashes.get(p.system)
        if q is None or code is None or not unanswered(p):
            out.append(p)
            continue
        sid = _asked_on(q)
        row = await simulations.get(session, sid) if sid else None
        run = reread(row, code, p.system, frame, runs) if row else None
        if run is not None:
            out.append(_fixed(p, run, q.id))
        else:
            update = {"left_out": True, "read_again": True, "question_id": q.id}
            out.append(Pick.model_validate(p.model_dump() | update))
    return out


@dataclass(frozen=True)
class Called:
    picks: list[Pick] | None
    """The picks to store: each open close call with its question, answered, or left
    out."""
    asked: int = 0
    left_out: int = 0
    waits: bool = False
    """A close call waits on someone: the CR goes back to ``awaiting_answers``."""
    settled: bool = False
    """A close call reused a decision in force: ``loop.settle`` runs."""
    repicked: bool = False
    """An answer moved a pick off the run the matrix shows: the cells are re-marked."""


async def check(  # noqa: PLR0913 - the finished run's parts, by name
    session: Session,
    cr: CrRow,
    picks: Sequence[Pick] | None,
    frame: Frame,
    matrix: Matrix | None,
    runs: Sequence[Run],
    *,
    used: bool,
    answered: Mapping[str, str],
) -> Called:
    """Fix each close call a person answered (``answered``: system to the chosen run's
    code hash, read at the job's start); ask each open one (none once the CR had its
    round: ``used``, read before this finish asked anything), writing its question
    onto its pick; a close call that can't be asked, or comes after the round, is
    left out. k = 3 rows (no picks) are untouched."""
    if picks is None or matrix is None or len(runs) != 2:
        return Called(None if picks is None else list(picks))
    listed = await questions.list_questions(session, cr.id)
    before = {q.key for q in listed}
    mine = {q.key: q for q in listed if q.detector == CLOSE_CALL}
    fixed = await _answers(session, picks, frame, runs, answered, mine)
    repicked = [p.run for p in fixed] != [p.run for p in picks]
    found = {p.system: draft(cr.id, p, frame, matrix, runs) for p in fixed if to_ask(p)}
    drafts = [d for d in found.values() if d is not None and d.key not in before]
    if drafts and not used:
        await asking.ask(session, cr, drafts)
    rows = {
        q.key: q
        for q in await questions.list_questions(session, cr.id)
        if q.detector == CLOSE_CALL and q.key not in before
    }
    out: list[Pick] = []
    asked = 0
    waits = settled = False
    for p in fixed:
        q = rows.get(key(p.system)) if p.system in found else None
        if q is not None:
            asked += 1
            waits = waits or q.status in WAITING | {"routed"}
            settled = settled or q.status in SETTLED
            out.append(p.model_copy(update={"question_id": q.id}))
        elif unanswered(p) and not p.left_out:
            # after the round, or not askable: the contract leaves it out
            out.append(p.model_copy(update={"left_out": True}))
        else:
            out.append(p)
    left = sum(o.left_out and not i.left_out for i, o in zip(picks, out, strict=True))
    return Called(out, asked, left, waits, settled, repicked)
