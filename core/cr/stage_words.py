"""The stage's words (``core.cr.stage``): names in the caller's terms,
lists, counts, a run's length and why a run stopped. Pure. No time is ever written
here: the web adds the stage's ``since``."""

import uuid
from collections.abc import Sequence

from core.agents.protolab.schemas import Matrix
from core.cr import sim_phase
from core.cr.bundle import Bundle
from core.cr.schemas import StageStep
from core.cr.sim_view import AGREE
from core.db.cr_rows import SimulationRow

STEP_NAMES: dict[StageStep, str] = {
    "understand": "Understand",
    "simulate": "Simulate",
    "approve": "Approve",
    "contract": "Contract",
}
LOGIQ_WHY = {
    "TimeoutError": "The model didn't answer in time",
    "timeout": "The model didn't answer in time",
    "model_auth": "INCEPTIQ's sign-in to its AI models has expired",
    "provider_error": "A model didn't answer",
    "schema_invalid": "LOGIQ's answer didn't pass its checks",
}
PROTOLAB_WHY = {
    "schema_invalid": "PROTOLAB's record definition didn't pass its checks",
    "frame_invalid": "PROTOLAB's record definition didn't pass its checks",
    "runs_failed": "None of PROTOLAB's runs finished",
    "no_scenarios": "No scenario held up when it ran",
    "model_auth": "INCEPTIQ's sign-in to its AI models has expired",
    "provider_error": "A model didn't answer",
    "execution": "The sandbox couldn't run the code",
    "timeout": "It took too long and was stopped",
    "sandbox_unavailable": "The sandbox wasn't answering",
    "index_missing": (  # ADR 0018 §4
        "The code index for the explored commit is gone. Explore again to read the "
        "code at its newest commit"
    ),
    "index_unavailable": "The code index couldn't be read from storage",
    "cancelled": "It was stopped",
}


def and_list(names: Sequence[str]) -> str:
    """ "A", "A and B", "A, B and C"."""
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def count(n: int, one: str, many: str | None = None) -> str:
    """ "1 question", "2 questions"."""
    return f"{n} {one if n == 1 else (many or one + 's')}"


def mmss(seconds: float) -> str:
    """m:ss, then h:mm:ss, as the web's run timer."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


def name_of(bundle: Bundle, person: uuid.UUID | None, caller: uuid.UUID) -> str:
    """ "you" for the caller, else the person's name ("Someone" for one gone)."""
    if person == caller:
        return "you"
    found = bundle.people.get(person) if person else None
    return found.display_name if found else "Someone"


def why(words: dict[str, str], kind: str | None) -> str:
    """A run's error kind in words; an unknown kind as itself."""
    if kind is None:
        return "It stopped"
    if kind in words:
        return words[kind]
    _, step, failure = kind.partition(":")
    if step:  # ``explorer:``, ``linker:`` or ``frame:``: a model call's failure
        if failure in words:
            return words[failure]
        # Note: classed by the exception's name, as ``llm.failure_kind`` returns it
        tail = "timeout" if "Timeout" in failure else "provider_error"
        return words.get(tail, "A model didn't answer")
    return f"It stopped with “{kind.replace('_', ' ')}”"


EVALUATING = "PROTOLAB is evaluating which run to pick"
"""Row 10 while the evaluator scores (ADR 0012 §12.15 j)."""


def evaluating(sim: SimulationRow) -> str:
    """Row 10's detail while the evaluator scores, by the run summary's rule
    (``pick_view.matrix_counts``): cells that agree, of the cells both runs answered
    (``cells - single``), over the provisional cells, inherited cases included."""
    shown = sim_phase.as_shown(sim)
    cells = Matrix.model_validate(shown.cells).cells if shown.cells else []
    marks = [c.agreement for c in cells]
    agree = sum(m in AGREE for m in marks)
    both = len(marks) - marks.count("single")
    return f"Both runs finished · they agree on {agree} of {count(both, 'result')}"
