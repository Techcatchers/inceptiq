"""The explore job's read step (ADR 0007 §3): LOGIQ's Explorer reads the functions code
chose and the linked planning line items' formulas (``explore_plan.line_items``), with
no transaction open. Code picks and caps the slices; the model only says what they
mean for this CR, and computes nothing.

**The premise check** (LOGIQ 0.9.0, CR-1062): when the request or the card says what
happens today and a slice plainly shows otherwise, the Explorer raises a
``premise_conflict``. Code makes it the requester's (ADR 0010 §1): key
``request.premise`` scoped to this CR and its wording, so it is asked once per wording
and never reused on another CR or after an edit (``cancel.edit`` supersedes it),
blocking, and never a department's (``decides`` intent, whatever the model
labelled it or the Matcher picks for its area).

One run per CR per snapshot: a stored reading is reused while every repo is at the
commit it read, every linked model at its version, the Explorer is the one that read it
(LOGIQ's ``VERSION`` and the prompt's hash, as the Linker's reuse keys on), and the CR
hasn't been reopened since. Note: notes can lag the card; re-run on a fingerprint change if that bites.
"""

import asyncio
import hashlib
import itertools
import json
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from pydantic import JsonValue

from core import llm
from core.agents.logiq import agent as logiq
from core.agents.logiq.agent import Reply, Slice
from core.agents.logiq.schemas import (
    Ambiguity,
    CodeAmbiguity,
    FunctionNote,
    HeldVerdict,
)
from core.agents.runtime.run import SchemaInvalidError, run
from core.cr import asking
from core.cr.asking import PREMISE, PREMISE_KEY, Draft
from core.cr.snapshot import System, link, notes, systems
from core.db.cr_rows import AgentRunRow, EventRow, ExplorationRow, RunResult
from core.knowledge.impact import SLICE_LINES, Impact
from core.logging import get_logger

HELD_QUESTIONS = "held"
"""The Clarifier's finding keeps its questions here, unasked, until the Explorer has
read the code (LOGIQ 0.12.0). Not ``core/cr/held.py``,
which is whether a simulation held."""
HELD_DROPPED = "held_dropped"
"""An ``explored`` event's held questions the code settled, so nobody was asked."""
MAX_FUNCTIONS = 12
MAX_LINES = 1200
UNREADABLE = "LOGIQ couldn't read the code"
log = get_logger("core.cr.explore")


@dataclass(frozen=True)
class Card:
    """What the Explorer reads beside the code, and the keys the CR already asks."""

    request: str
    text: str
    asked: frozenset[str]
    replies: tuple[Reply, ...] = ()
    """The owner's replies, read as part of the request (ADR 0008 §1)."""
    held: tuple[Ambiguity, ...] = ()
    """The Clarifier's questions still to judge against the code."""
    since: datetime | None = None
    """When the newest decision in force was made: a reading older than it is read
    again, with the answer on the card."""


@dataclass
class Reading:
    notes: list[FunctionNote] | None = None
    """None when the Explorer didn't read (nothing chosen, refused twice, failed)."""
    drafts: list[Draft] = field(default_factory=list[Draft])
    run: tuple[datetime, RunResult] | None = None
    """The Explorer's run to record, with when it started."""
    finding: str | None = None
    failed: str | None = None
    """``explorer:<kind>``: a provider error, so the job fails and Retry re-runs it."""
    sent: int = 0
    """The functions read; ``items`` the planning line items."""
    items: int = 0
    dropped: int = 0
    already_asked: int = 0
    reused: bool = False
    held_dropped: list[JsonValue] = field(default_factory=list[JsonValue])
    """The held questions the code settled: each one's key, words, why and lines."""


def card_text(
    understood: str | None,
    slots: Sequence[tuple[str, str | None]],
    decided: Sequence[tuple[str, str]],
    asked: Sequence[tuple[str, str]],
) -> str:
    """The card as the Explorer sees it: JSON, every part labelled. The Linker and
    PROTOLAB read it too, so the held questions join it only in the Explorer's
    message (``with_held``)."""
    return json.dumps(
        {
            "understood": understood,
            "slots": [{"slot": s, "value": v} for s, v in slots],
            "decisions": [{"key": k, "value": v} for k, v in decided],
            "questions": [{"key": k, "text": t} for k, t in asked],
        },
        ensure_ascii=False,
    )


def with_held(card: str, held: Sequence[Ambiguity]) -> str:
    """The card with the questions the Clarifier held for the code, for the Explorer
    alone; the card as it was when none are held."""
    if not held:
        return card
    found: dict[str, object] = json.loads(card)
    found[HELD_QUESTIONS] = [
        {
            "key": a.key,
            "question": a.question,
            "options": [{"id": o.id, "text": o.text} for o in a.options],
        }
        for a in held
    ]
    return json.dumps(found, ensure_ascii=False)


def slices(found: Sequence[tuple[System, Impact]]) -> tuple[list[Slice], int]:
    """The chosen functions by rank, at most ``MAX_FUNCTIONS`` of ``SLICE_LINES`` lines
    each and ``MAX_LINES`` in all, dropping whole functions from the lowest rank.
    Returns them and how many chosen functions weren't sent."""
    chosen = sorted(
        (
            (symbol.rank or 10**9, order, symbol, system.commit or "")
            for order, (system, impact) in enumerate(found)
            for symbol in impact.symbols
            if symbol.source
        ),
        key=lambda item: (item[0], item[1]),
    )
    total = sum(len(impact.symbols) for _, impact in found)
    pieces = [
        Slice(
            ref=symbol.ref,
            path=symbol.path,
            commit=commit,
            start_line=symbol.start_line,
            lines=tuple((symbol.source or "").splitlines()[:SLICE_LINES]),
        )
        for _, _, symbol, commit in chosen[:MAX_FUNCTIONS]
    ]
    # Note: MAX_FUNCTIONS x SLICE_LINES == MAX_LINES, so the total cap holds by
    # construction; drop whole functions from the lowest rank here if either changes.
    return pieces, total - len(pieces)


def within(
    code: list[Slice], dropped: int, items: Sequence[Slice]
) -> tuple[list[Slice], list[Slice], int]:
    """``MAX_LINES`` over everything sent: the linked line items first (short formulas,
    what a claim about today is checked against), then the functions by rank, cut
    where the next one doesn't fit. Returns the functions, the line items and how many
    of either weren't sent."""
    ordered = [*items, *code]
    totals = itertools.accumulate(len(p.lines) for p in ordered)
    sent = [p for p, total in zip(ordered, totals, strict=True) if total <= MAX_LINES]
    kept = [p for p in sent if p.kind == "code"]
    lines = [p for p in sent if p.kind != "code"]
    return kept, lines, dropped + len(ordered) - len(sent)


def _done(row: ExplorationRow) -> dict[str, str | None]:
    """What a reading read at: each ``done`` repo's commit and each linked model's
    version."""
    found = {s.object: s.commit for s in systems(row) if s.state == "done"}
    stored = link(row)
    if stored is not None and stored.plan is not None:
        found |= {m: stored.commits.get(m) for m in stored.plan.models}
    return found


def reusable(
    current: ExplorationRow,
    prior: Sequence[ExplorationRow],
    events: Sequence[EventRow],
    runs: Sequence[AgentRunRow],
    prompt_hash: str,
    since: datetime | None = None,
) -> list[FunctionNote] | None:
    """A stored reading of the same commits by this Explorer, if the CR wasn't
    reopened and nothing was decided ``since`` it was read. A row is this Explorer's
    when its run (``runs``: the CR's) has LOGIQ's ``VERSION`` and ``prompt_hash``; a
    reused reading records no run, so the one it reused is found further on."""
    ours = {
        r.id for r in runs if (r.version, r.prompt_hash) == (logiq.VERSION, prompt_hash)
    }
    commits = _done(current)
    for row in prior:
        if (
            row.id == current.id
            or row.notes is None
            or row.agent_run_id not in ours
            or _done(row) != commits
        ):
            continue
        reopened = any(
            e.to_status == "reopened" and e.at > row.started_at for e in events
        )
        answered = since is not None and since > row.started_at
        return None if reopened or answered else list(notes(row).values())
    return None


def _result(
    outcome: str, kind: str | None, meter: llm.Meter | None, trace: str
) -> RunResult:
    return RunResult(
        outcome=outcome,
        error_kind=kind,
        trace_id=trace,
        purpose="explore",
        **(meter or llm.Meter()).spent(),
        # built as the call returns; stored at the explore's finish
        ended_at=datetime.now(UTC),
    )


def premise_scope(cr_id: str, request: str) -> dict[str, str]:
    """This CR at this wording: an edit's premise is a new question, never answered by
    the old wording's decision (``routing.reuse`` needs the scopes to overlap)."""
    wording = hashlib.sha256(request.encode()).hexdigest()[:16]
    return {"cr": cr_id, "wording": wording}


def premise(item: CodeAmbiguity, scope: dict[str, str]) -> CodeAmbiguity:
    """A ``premise_conflict`` as asked, whatever the model wrote: blocking, the
    requester's (``decides`` intent), at ``PREMISE_KEY`` in ``premise_scope``. Any
    other detector as it came."""
    if item.detector != PREMISE:
        return item
    return item.model_copy(
        update={
            "key": PREMISE_KEY,
            "scope": scope,
            "blocking": True,
            "decides": "intent",
        }
    )


def _against(ref: str, cited: Sequence[int], piece: Slice) -> dict[str, JsonValue]:
    lines: list[JsonValue] = list(cited)
    if piece.kind == "planning":
        return {"planning": {"ref": ref, "lines": lines, "version": piece.commit}}
    return {"code": {"ref": ref, "lines": lines, "commit": piece.commit}}


def given_against(item: CodeAmbiguity, piece: Slice) -> dict[str, JsonValue]:
    """Where the source raised it: a function's lines at its commit (``code``, which
    Impact links), or a line item's at its model's version (``planning``)."""
    return _against(item.ref, item.lines, piece)


def judged(
    held: Sequence[Ambiguity],
    verdicts: Sequence[HeldVerdict],
    sent: dict[str, Slice],
) -> tuple[list[Draft], list[JsonValue]]:
    """The held questions to ask, each with the lines that show its choice when its
    verdict cites some, and the ones the code settled, with what settles them. A held
    question is asked unless its verdict says not and cites lines of a sent slice."""
    by_key = {v.key: v for v in verdicts}
    ask: list[Draft] = []
    settled: list[JsonValue] = []
    for item in held:
        v = by_key.get(item.key)
        piece = sent.get(v.ref) if v and v.ref else None
        cites = (
            v is not None
            and piece is not None
            and bool(v.lines)
            and all(piece.start_line <= n <= piece.end_line for n in v.lines)
        )
        if v is not None and piece is not None and cites and not v.ask:
            settled.append(
                {
                    "key": item.key,
                    "question": item.question,
                    "why": v.why,
                    **_against(piece.ref, v.lines, piece),
                }
            )
            continue
        where = _against(piece.ref, v.lines, piece) if v and piece and cites else None
        ask.append(_explained(asking.draft(item, where), v))
    return ask, settled


def _explained(draft: Draft, verdict: HeldVerdict | None) -> Draft:
    """A held question's options with the lines its verdict wrote for them, by id."""
    lines = {d.id: d.detail for d in verdict.details} if verdict else {}
    options: list[JsonValue] = [
        {**o, "detail": lines.get(str(o.get("id")))} if isinstance(o, dict) else o
        for o in draft.options
    ]
    return replace(draft, options=options)


def fresh(
    output: list[CodeAmbiguity],
    asked: frozenset[str],
    scope: dict[str, str],
) -> list[CodeAmbiguity]:
    """The reply's questions the CR doesn't ask yet, one per key, premises shaped in
    ``scope``. Count-only: ``asking.ask`` is what never asks a key twice; this feeds
    ``explored``."""
    kept: list[CodeAmbiguity] = []
    for item in (premise(a, scope) for a in output):
        if item.key not in asked and all(k.key != item.key for k in kept):
            kept.append(item)
    return kept


async def read(  # noqa: PLR0913 - the step's inputs, by name
    card: Card,
    found: Sequence[tuple[System, Impact]],
    *,
    current: ExplorationRow,
    prior: Sequence[ExplorationRow],
    events: Sequence[EventRow],
    trace_id: str,
    items: Sequence[Slice] = (),
    runs: Sequence[AgentRunRow] = (),
) -> Reading:
    """Read the slices, the linked line items' among them, or reuse the reading of
    the same snapshot by the same Explorer (``runs``: the CR's agent runs). Never
    raises for the model: a provider error is ``failed``, two invalid replies a
    finding."""
    code, items, dropped = within(*slices(found), items)
    pieces = [*code, *items]
    as_held = [asking.draft(a) for a in card.held]  # no code to judge them against
    if not pieces:
        return Reading(dropped=dropped, drafts=as_held)
    prompt = logiq.explorer_instruction()
    kept = (
        None
        if card.held
        else reusable(current, prior, events, runs, prompt.prompt_hash, card.since)
    )
    if kept is not None:
        return Reading(notes=kept, dropped=dropped, reused=True)
    held = [a.key for a in card.held]
    text = with_held(card.text, card.held)
    started = datetime.now(UTC)
    log.info("agent.run_started", outcome="ok", attrs={"agent": "LOGIQ.explorer"})
    with llm.metered() as meter:  # a failed call's tries too
        try:
            result = await run(
                logiq.EXPLORER,
                prompt.text,
                logiq.explorer_message(card.request, text, pieces, card.replies),
                check=logiq.explorer_check(
                    card.request, text, pieces, card.replies, held
                ),
            )
        except SchemaInvalidError as error:
            log.warning("agent.schema_invalid", outcome="error")
            outcome = _result("schema_invalid", "schema_invalid", error.meter, trace_id)
            return Reading(
                run=(started, outcome),
                drafts=as_held,
                finding=UNREADABLE,
                sent=len(code),
                items=len(items),
                dropped=dropped,
            )
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - a provider failure is a ledger fact
            kind = llm.failure_kind(error)
            return Reading(
                run=(started, _result("error", kind, meter, trace_id)),
                failed=f"explorer:{kind}",
                sent=len(code),
                items=len(items),
                dropped=dropped,
            )
    output = result.output
    sent = {p.ref: p for p in pieces}
    new = fresh(
        output.ambiguities, card.asked, premise_scope(current.cr_id, card.request)
    )
    ask, settled = judged(card.held, output.held, sent)
    drafts = ask + [asking.draft(a, given_against(a, sent[a.ref])) for a in new]
    ok = _result("ok", None, result.meter, trace_id).model_copy(
        update={"prompt_hash": prompt.prompt_hash}
    )
    log.info("agent.run_finished", outcome="ok", attrs={"attempts": result.attempts})
    return Reading(
        notes=list(output.notes),
        drafts=drafts,
        run=(started, ok),
        sent=len(code),
        items=len(items),
        dropped=dropped,
        already_asked=len(output.ambiguities) - len(new),
        held_dropped=settled,
    )
