"""PROTOLAB's model calls for the simulate job (ADR 0012 §3): the frame, then one
system's logic for one of the k runs. Each is one structured reply through the
runtime, with code's checks as its rules, so a refused reply gets the one retry with
the problems listed (PRD 14 §4) and a second refusal is a recorded failure. A draft
(check 6) never earns a retry, which would cost a second full call: one check 6
refuses is dropped, and the logic and its figures stand (``draft_refused``). A today or
after line that still states a number word on the last reply is dropped the same way
(``line_dropped``, 0.6.1), and the frame's last reply is cleaned where only its display
or a claim is wrong (``frame_clean``, 0.6.3).

No sandbox here: ``core.cr.prototype`` passes in the AST lint and runs the code.
Never raises for the model: a provider error is ``outcome = "error"``.
"""

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from core import llm
from core.agents.protolab import (
    agent,
    cases_check,
    evaluation_check,
    frame_clean,
    no_change,
)
from core.agents.protolab.accept import (
    Lint,
    frame_problems,
    lines_dropped,
    lines_kept,
    logic_problems,
)
from core.agents.protolab.case_schemas import Cases
from core.agents.protolab.draft_check import draft_problems
from core.agents.protolab.eval_schemas import EvalInput, Evaluation
from core.agents.protolab.inputs import Inputs, SystemIn
from core.agents.protolab.mapping import map_problems
from core.agents.protolab.schemas import INHERITED_ID, READ_ID, Change, Frame, Logic
from core.agents.runtime.run import AgentSpec, Check, SchemaInvalidError, run
from core.db.cr_rows import RunResult
from core.logging import get_logger

ROW = READ_ID  # one prefix with logic_message's guard
"""A connected database's row in a stored frame's records (ADR 0012 §3a)."""
MAX_PROBLEMS = 20
"""Problems listed for a retry: enough to fix, short enough to read."""
RETRY_RUN = (
    "\n\nYour previous programs were checked by running them, and failed:\n"
    "<problems>\n{problems}\n</problems>\nReply again with programs that run."
)
log = get_logger("core.cr.prototype")


@dataclass(frozen=True)
class Called[T: BaseModel]:
    """One model call: its accepted reply (None when refused twice or failed), when it
    started, and its ledger result (tokens, cost, the prompt hash)."""

    output: T | None
    started: datetime
    result: RunResult
    problems: str | None = None
    """Why the second reply was refused, for the run's failures."""
    attempts: int = 1
    """Replies asked for: 2 when the first was refused (check or schema)."""
    draft_refused: str | None = None
    """Why the accepted reply's draft was dropped (check 6 on the last reply)."""
    lines_dropped: str | None = None
    """The today and after lines dropped from the last reply for a number word."""
    clipped: tuple[str, ...] = ()
    """The accepted reply's prose fields clipped to their caps, by name."""
    cleaned: tuple[str, ...] = ()
    """What the frame's last reply had cleaned (``frame_clean``), for the runs' waived
    failures."""


def joined(problems: list[str]) -> str | None:
    """One line per problem, at most ``MAX_PROBLEMS``; None for none."""
    return "\n".join(problems[:MAX_PROBLEMS]) if problems else None


MAX_REFUSALS = 20
"""The frame's problems kept on a refused simulation: what a retry lists."""
MAX_REFUSAL_CHARS = 300


def refusals(problems: str | None) -> list[str] | None:
    """The frame's last refusal as plain lines, for admins: code's checks, one
    a line inside ``<problems>`` (``agent.data``'s escape undone), or the schema's
    errors, ``; ``-joined. They quote names, params and figures the model wrote, never a
    row: rows never reach a model."""
    if problems is None:
        return None
    if problems.startswith("<problems>"):
        lines = problems.removeprefix("<problems>").removesuffix("</problems>")
        found = lines.splitlines()
    else:
        found = problems.split("; ")
    kept = [agent.undata(p.strip())[:MAX_REFUSAL_CHARS] for p in found if p.strip()]
    return kept[:MAX_REFUSALS]


@dataclass(frozen=True)
class Refusal:
    """One refused reply, for the eval's failures file: the agent, its alias, which
    attempt, and code's problems as plain lines (``refusals``): names, params and
    figures the model wrote, never a record's values or a row."""

    agent: str
    model: str
    attempt: int
    problems: list[str]


_WATCHED: ContextVar[list[Refusal] | None] = ContextVar(
    "protolab_refusals", default=None
)


@contextmanager
def watched() -> Generator[list[Refusal]]:
    """Every refused reply made inside, with its problems. The eval opens one per case;
    the simulate job never does, so production keeps nothing."""
    seen: list[Refusal] = []
    token = _WATCHED.set(seen)
    try:
        yield seen
    finally:
        _WATCHED.reset(token)


def _watch(spec: AgentSpec[Any], refused: tuple[str, ...]) -> None:
    seen = _WATCHED.get()
    if seen is not None:
        seen += [
            Refusal(spec.name, spec.model, n, refusals(p) or [])
            for n, p in enumerate(refused, 1)
        ]


@dataclass(frozen=True)
class _Ledger:
    """What a call's ``agent_run`` row says besides how it ended."""

    trace: str
    digest: str
    purpose: str
    run: int | None = None


def _result(
    outcome: str, kind: str | None, meter: llm.Meter, ledger: _Ledger
) -> RunResult:
    spent = meter.spent()
    # plain lines, as ``simulation.refusals`` keeps the frame's: no ``<problems>``
    # block, the data escape undone, 300 characters each
    lines = [line for p in spent["refused"] or [] for line in refusals(p) or []]
    spent["refused"] = lines or None
    return RunResult(
        outcome=outcome,
        error_kind=kind,
        prompt_hash=ledger.digest,
        trace_id=ledger.trace,
        purpose=ledger.purpose,
        run=ledger.run,
        **spent,
        ended_at=datetime.now(UTC),  # built as the call returns; stored at the finish
    )


def _run_of(spec: AgentSpec[Any]) -> int:
    """Which run a frame or cases call is: the generator its alias is (§12.4's swap)."""
    return agent.GENERATORS.index(spec.model) + 1


async def _call[T: BaseModel](
    spec: AgentSpec[T],
    prompt: str,
    message: str,
    check: Check[T],
    ledger: _Ledger,
    *,
    last: Check[T] | None = None,
) -> Called[T]:
    started = datetime.now(UTC)
    log.info("agent.run_started", outcome="ok", attrs={"agent": spec.name})
    with llm.metered() as meter:  # a failed call's tries too
        try:
            done = await run(spec, prompt, message, check=check, last=last)
        except SchemaInvalidError as error:
            _watch(spec, error.refused)
            shapes = {  # counts only, never the text (PRD 16): why it didn't parse
                "reply_chars": [s.chars for s in error.shapes],
                "empty": [s.chars == 0 for s in error.shapes],
                "finish": [s.finish for s in error.shapes],
            }
            log.warning(
                "agent.schema_invalid",
                outcome="error",
                attrs={"agent": spec.name, "model": spec.model, **shapes},
            )
            result = _result("schema_invalid", "schema_invalid", meter, ledger)
            return Called(None, started, result, str(error), attempts=2)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - a provider failure is a ledger fact
            kind = llm.failure_kind(error)
            log.warning("agent.run_finished", outcome="error", error={"kind": kind})
            return Called(None, started, _result("error", kind, meter, ledger))
    _watch(spec, done.refused)
    attrs = {"attempts": done.attempts, "clipped": len(done.clipped)}  # a count only
    log.info("agent.run_finished", outcome="ok", attrs=attrs)
    result = _result("ok", None, meter, ledger)
    return Called(
        done.output, started, result, attempts=done.attempts, clipped=done.clipped
    )


def _delimited(problems: list[str]) -> str | None:
    """The problems as data for the retry: they quote sent names (tables, columns,
    refs), which the business controls."""
    text = joined(problems)
    return None if text is None else f"<problems>\n{agent.data(text)}\n</problems>"


async def frame(
    inputs: Inputs, trace: str, spec: AgentSpec[Frame] = agent.FRAME
) -> Called[Frame]:
    """The frame, on ``spec`` (Run 2's for §12.4's swap). A connected database's map
    gets the one retry too, but a map still refused on the last reply doesn't refuse
    the frame: its generated records stand, and ``records.gather`` records the
    fallback, ``map_refused`` (§3a). Check 10 (ADR 0015 §4) is waived the same way: a
    frame that still drops a signed name stands, and the cases that no longer fit are
    left out with their reason. So is check 11: a constant of the code still left out
    refuses only the runs that need it. The last reply is checked, and returned, as
    ``frame_clean`` cleans it: number words in its statement, entity or titles, a claim
    nothing can try, figures as values (0.6.3)."""
    prompt = agent.frame_instruction()
    tables = inputs.table_map()

    def rules(output: Frame) -> str | None:
        return _delimited(frame_problems(output, inputs) + map_problems(output, tables))

    def last(output: Frame) -> str | None:
        clean, _ = frame_clean.cleaned(output, inputs)
        return _delimited(frame_problems(clean, inputs, last=True))

    called = await _call(
        spec,
        prompt.text,
        agent.frame_message(inputs),
        rules,
        _Ledger(trace, prompt.prompt_hash, "frame", _run_of(spec)),
        last=last,
    )
    if called.output is None or called.attempts == 1:  # the first reply passed whole
        return called
    output, done = frame_clean.cleaned(called.output, inputs)
    return replace(called, output=output, cleaned=tuple(done))


def without_rows(frame: Frame) -> Frame:
    """The frame as a model may read it: a connected database's rows (``row:`` ids,
    ADR 0012 §3a) and inherited cases (``I-`` ids, ADR 0015 §4) never reach a model;
    the sandbox still runs on every record. One rule for every prompt, act 6's too."""
    records = [
        r for r in frame.records if not str(r.get("id", "")).startswith(agent.CODES_IDS)
    ]
    scenarios = [s for s in frame.scenarios if not s.id.startswith(INHERITED_ID)]
    if len(records) == len(frame.records) and len(scenarios) == len(frame.scenarios):
        return frame
    return frame.model_copy(update={"records": records, "scenarios": scenarios})


async def cases(
    spec: AgentSpec[Cases], inputs: Inputs, accepted: Frame, trace: str
) -> Called[Cases]:
    """Run 2's own cases against the accepted skeleton (§12.4), with ``cases_check``'s
    rules and the one retry. ``accepted`` holds Run 1's generated and kept records,
    never a read row (``without_rows``)."""
    prompt = agent.cases_instruction()
    shown = without_rows(accepted)

    def rules(output: Cases) -> str | None:
        return _delimited(cases_check.problems(output, shown, inputs))

    return await _call(
        spec,
        prompt.text,
        agent.cases_message(inputs, shown),
        rules,
        _Ledger(trace, prompt.prompt_hash, "cases", _run_of(spec)),
    )


async def evaluate(
    spec: AgentSpec[Evaluation], given: EvalInput, trace: str
) -> Called[Evaluation]:
    """One order of the evaluator (§12.6) on code's ``given``, with
    ``evaluation_check``'s rules and the one retry; a second refusal is
    ``schema_invalid``, a provider failure ``error``."""
    prompt = agent.evaluate_instruction()

    def rules(output: Evaluation) -> str | None:
        return _delimited(evaluation_check.problems(output, given))

    return await _call(
        spec,
        prompt.text,
        agent.evaluate_message(given),
        rules,
        _Ledger(trace, prompt.prompt_hash, "evaluate"),
    )


TODAY = Change(needed=False, why="Today's logic, read again")
"""The change act 6 checks in place of the run's: the contract's is put back after
(``core.cr.rederive``)."""


def as_is_only(output: Logic) -> Logic:
    """Act 6 reads today's logic only (ADR 0012 §6): the to-be stays the contract's,
    so a run's to-be is set to its as-is, its "after" lines, change and draft
    neutralised. A to-be-side field then never refuses an as-is that passes."""
    return output.model_copy(
        update={"to_be": output.as_is, "after": [], "change": TODAY, "draft": None}
    )


async def logic(  # noqa: PLR0913 - one derivation's inputs, by name
    spec: AgentSpec[Logic],
    inputs: Inputs,
    accepted: Frame,
    system: SystemIn,
    lint: Lint,
    *,
    trace: str,
    ran: str | None = None,
    today_only: bool = False,
) -> Called[Logic]:
    """One run's logic for ``system``; ``ran`` lists the problems its programs had in
    the sandbox, for the one retry after execution; ``today_only`` keeps the as-is
    half alone (``as_is_only``), checked and returned."""
    prompt = agent.logic_instruction()
    sources = inputs.sources()

    def mine(output: Logic) -> Logic:
        return as_is_only(output) if today_only else output

    def drafted(output: Logic) -> list[str]:
        return draft_problems(output, system, accepted, sources)

    def rules(output: Logic) -> str | None:
        """Only the logic earns the one retry: a draft costs no second call, and one
        check 6 refuses is dropped below."""
        return _delimited(logic_problems(mine(output), system, accepted, inputs, lint))

    def last(output: Logic) -> str | None:
        """The last reply's rules, on the reply as ``lines_dropped`` cleans it below: a
        line's number word drops the line, the why's its sentence."""
        clean, _ = lines_dropped(mine(output), accepted, inputs)
        found = logic_problems(clean, system, accepted, inputs, lint, last=True)
        return _delimited(found)

    message = agent.logic_message(inputs, without_rows(accepted), system)
    if ran is not None:
        message += RETRY_RUN.format(problems=agent.data(ran))
    ledger = _Ledger(trace, prompt.prompt_hash, "logic")  # its run: ``runs.run_logic``
    called = await _call(spec, prompt.text, message, rules, ledger, last=last)
    if called.output is None:
        return called
    output, gone = lines_dropped(
        lines_kept(mine(called.output), accepted, inputs), accepted, inputs
    )
    output = no_change.applied(output, accepted)  # nothing to propose on a what-if
    if refused := joined(drafted(output)):
        output = output.model_copy(update={"draft": None})
    return replace(
        called, output=output, draft_refused=refused, lines_dropped=joined(gone)
    )
