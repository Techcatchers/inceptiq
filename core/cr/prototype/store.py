"""The simulate job's database side (ADR 0012 §7): open the ``simulation`` row with what
PROTOLAB reads, then finish it with the outcome, the frame, the records, the k runs,
the cells and the canonical run, beside an ``agent_run`` row per model run. Each step
is one transaction; no model or sandbox call runs inside one."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from core.agents.protolab.inputs import Inputs
from core.cr import areas, coverage, loop, options
from core.cr.asking import keys_areas
from core.cr.bundle import KEPT, LOGIQ, Bundle, load
from core.cr.kept import Kept, from_bundle
from core.cr.loop import current_fingerprint
from core.cr.pricing import Swept
from core.cr.prototype import close_call, guess, inherited, reuse
from core.cr.prototype.derive import refusals
from core.cr.prototype.inherited import Source
from core.cr.prototype.inputs import Read, decided, read
from core.cr.prototype.pipeline import Outcome
from core.cr.prototype.reuse import reusable
from core.cr.prototype.store_interim import ledger, linked
from core.cr.prototype.store_interim import shown as shown_of
from core.db import Session, session_scope
from core.db.cr_rows import CrRow, NewSimulation, SimulationRow
from core.db.repos import contracts, crs, questions, simulations
from core.logging import get_logger

SIMULATES = frozenset({"in_business_review"})
"""Where PROTOLAB runs (§8.7): after every blocking question is settled."""
AGENT = "PROTOLAB"
log = get_logger("core.cr.prototype")


@dataclass(frozen=True)
class Started:
    cr: CrRow
    simulation_id: str
    fingerprint: str
    prior: SimulationRow | None = None
    """The latest ``ok`` simulation to re-run with no model (only kept records
    changed, §4); None for a full run."""
    kept: tuple[Kept, ...] = ()
    lite: Inputs | None = None
    """The request and decisions, for the re-run's figure check."""
    answered: Mapping[str, str] = field(default_factory=dict[str, str])
    """Each system whose close call was answered with a run: its code hash (§12.8)."""


def basis_of(bundle: Bundle) -> str:
    """The fingerprint without kept records (§4) and without a close call's answer
    that picks a run (§12.8): equal before and after a keep or that answer, so either
    re-runs with no model. "Neither" stays in: it is a decision the runs must read."""
    rest = [e for e in bundle.examples if e.kind != KEPT]
    asked = [q for q in bundle.questions if close_call.chosen(bundle, q) is None]
    return current_fingerprint(replace(bundle, examples=rest, questions=asked))


async def fingerprint_of(session: Session, cr: CrRow) -> str:
    """The CR's fingerprint, or the one its decisions make before ``settle`` stored
    one (a CR that never had a question)."""
    return cr.fingerprint or current_fingerprint(await load(session, cr))


async def start(cr_id: str, fingerprint: str) -> Started | None:
    """Open a simulation at ``fingerprint``; None when the CR has moved on (another
    fingerprint, a status that doesn't simulate, or archived): an old run is dropped
    here. It says whether the latest ``ok`` simulation can be re-run with no model."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        if cr is None or cr.status not in SIMULATES or cr.archived_at is not None:
            return None
        bundle = await load(session, cr)
        if (cr.fingerprint or current_fingerprint(bundle)) != fingerprint:
            return None
        basis = basis_of(bundle)
        kept = tuple(from_bundle(bundle))  # a bad kept row fails before the row opens
        prior = await simulations.latest_ok(session, cr.id)
        row = await simulations.create(
            session,
            cr.org_id,
            cr.id,
            NewSimulation(fingerprint=fingerprint, basis=basis),
        )
    decisions, questions, bound = decided(bundle)
    lite = Inputs(
        request=cr.text,
        card="",
        decisions=tuple(decisions),
        questions=tuple(questions),
        bound=tuple(bound),
    )
    return Started(
        cr,
        row.id,
        fingerprint,
        prior if reusable(prior, fingerprint, basis, bundle) else None,
        kept,
        lite,
        close_call.answered(bundle),
    )


async def _sources(bundle: Bundle, got: Read) -> tuple[Source, ...]:
    """The baselines the CR overlaps on the refs PROTOLAB reads now (ADR 0015 §3),
    newest first, each version with its closed contract and pinned simulation."""
    touched = {s.ref.id: [p.ref for p in s.pieces] for s in got.inputs.systems}
    found = coverage.baselines(bundle.cr, touched, bundle.closed)
    if not found:
        return ()
    log.info(
        "contract.overlap_found",
        cr_id=bundle.cr.id,
        outcome="ok",
        attrs={"baselines": len({(b.cr, b.version) for b in found})},
    )
    grouped: dict[tuple[str, int], list[coverage.Baseline]] = {}
    for b in found:
        grouped.setdefault((b.cr, b.version), []).append(b)
    out: list[Source] = []
    async with session_scope() as session:
        for (cr, version), mine in grouped.items():
            row = await contracts.version(session, cr, version)
            assert row is not None  # noqa: S101 - bundle.closed just read it
            pinned = await simulations.frame_records(session, row.simulation_id)
            assert pinned is not None  # noqa: S101 - the foreign key holds it
            frame, records = pinned
            assert frame is not None  # noqa: S101 - a contract pins an ok run
            out.append(Source(mine, row, frame, records))
    return tuple(out)


async def inputs(started: Started, *, embeddings: bool) -> Read:
    """What PROTOLAB reads, outside the start's lock, with the baselines whose signed
    scenarios it runs again (ADR 0015 §4). This session closes before the read, which
    may embed the query (a model call) between sessions of its own."""
    async with session_scope() as session:
        bundle = await load(session, started.cr)
        slots = await crs.list_slots(session, started.cr.id)
    got = await read(bundle, slots, embeddings=embeddings)
    found = await _sources(bundle, got)
    signed = tuple(inherited.skeleton(s) for s in found)  # check 10's <signed> blocks
    return replace(got, inherited=found, inputs=replace(got.inputs, signed=signed))


@dataclass(frozen=True)
class _Round:
    cr: CrRow
    guesses: guess.Checked
    calls: close_call.Called


async def _round(
    session: Session, cr: CrRow | None, started: Started, done: Outcome
) -> _Round | None:
    """The CR's one PROTOLAB round (§5, §12.8): the guess check, then the close calls,
    on an ``ok`` run whose locked CR still simulates at its fingerprint; None
    otherwise. Whether the round is used is read once, before either asks, so the two
    share it. A CR with no stored fingerprint gets the run's, so its options price
    against it."""
    if done.outcome != "ok" or done.frame is None or not done.picks:
        return None
    if cr is None or cr.status not in SIMULATES:
        return None
    if await fingerprint_of(session, cr) != started.fingerprint:
        return None
    if cr.fingerprint is None:
        cr = await crs.update_cr(session, cr.id, fingerprint=started.fingerprint)
    used = guess.had_round(await questions.list_questions(session, cr.id))
    checked = await guess.check(
        session,
        cr,
        done.frame,
        done.swept,
        len(done.runs),
        done.picks,
        per_run=done.pick_rows is not None,
    )
    calls = await close_call.check(
        session,
        cr,
        done.pick_rows,
        done.frame,
        done.matrix,
        done.runs,
        used=used,
        answered=started.answered,
    )
    return _Round(cr, checked, calls)


@dataclass(frozen=True)
class Finished:
    guessed: tuple[str, ...] = ()
    """Each assumed param's status, for the run's log (counts only)."""
    settled: bool = False
    """The CR's decisions moved in the finish (a reused decision): the caller queues
    PROTOLAB again after the commit."""
    close_calls_asked: int = 0
    close_calls_left_out: int = 0


async def _resolve_areas(started: Started, done: Outcome) -> None:
    """Resolve the round's areas before the finishing transaction, only when it can
    ask: an ``ok`` run with a guess or a close call to ask, a CR still in business
    review, and its one round unused. A Keep's re-run resolves only its close calls
    (a kept record can split an ``agree``); a CR past its round makes no model call
    (ADR 0014 §2)."""
    if done.outcome != "ok" or done.frame is None or not done.picks:
        return
    keys = (
        []
        if started.prior is not None
        else guess.guess_keys(
            done.frame,
            done.swept,
            len(done.runs),
            done.picks,
            per_run=done.pick_rows is not None,
        )
    )
    keys += [
        close_call.key(p.system) for p in done.pick_rows or [] if close_call.to_ask(p)
    ]
    if not keys:
        return
    async with session_scope() as session:
        cr = await crs.get_cr(session, started.cr.id)
        asked = await questions.list_questions(session, started.cr.id)
    if cr is None or cr.status not in SIMULATES or guess.had_round(asked):
        return
    await areas.resolve(cr.org_id, cr.project_id, keys_areas(keys))


async def finish(started: Started, done: Outcome) -> Finished:
    """Store the outcome on the open row, with the runs' ledger IDs; on an ``ok`` run,
    the CR's one round asks its guesses and close calls (§5, §12.8; a close call after
    the round is left out), the open questions' options are priced from the sweep and
    the two runs (§8.7), and a question asked waits for its answer (``loop.reopen``).
    The CR is locked first, before the ledger rows' key locks. The guesses' areas are
    resolved first, before that transaction (ADR 0014 §2). Each system records the
    index's edges among its slices (``flow_links.recorded``). A CR archived meanwhile gets
    the run as ``error``/``cancelled``, as Archive's abort leaves it, with its model
    spend recorded: no round, no reopen, no settle."""
    await _resolve_areas(started, done)
    async with session_scope() as session:
        cr = await crs.get_cr(session, started.cr.id, for_update=True)
        # the interim recorded the calls before the evaluator's (§12.15 c): only the
        # later ones are written, after the stored IDs, so each call has one row
        open_row = await simulations.get(session, started.simulation_id)
        prior = list(open_row.agent_run_ids) if open_row else []
        ids = prior + await ledger(session, started.cr, done, stored=len(prior))
        if cr is not None and cr.archived_at is not None:
            # Archived while it ran (the abort lost the race): it fails as an abort
            # would, its spend kept, so nothing asks or settles while archived.
            await simulations.finish(
                session,
                started.simulation_id,
                outcome="error",
                error_kind="cancelled",
                ended_at=datetime.now(UTC),
                agent_run_ids=ids,
            )
            return Finished()
        runs = linked(done, ids)
        found = await _round(session, cr, started, done)
        picks = found.calls.picks if found else done.pick_rows
        shown = done.matrix
        if found and found.calls.repicked and picks and shown and done.frame:
            shown = reuse.marked(done.runs, picks, shown, done.frame.outputs)
        shown, baselines = await shown_of(session, started.cr.project_id, done, shown)
        if any(b.scenarios or b.left_out for b in baselines):
            attrs = inherited.counts(baselines)
            log.info(
                "simulation.inherited", cr_id=started.cr.id, outcome="ok", attrs=attrs
            )
        row = await simulations.finish(
            session,
            started.simulation_id,
            outcome=done.outcome,
            error_kind=done.error_kind,
            ended_at=datetime.now(UTC),
            frame=done.frame.model_dump(mode="json") if done.frame else None,
            records=[r.model_dump(mode="json") for r in done.records],
            record_source=done.record_source,
            runs=[r.model_dump(mode="json") for r in runs],
            cells=shown.model_dump(mode="json") if shown else None,
            canonical=done.canonical,
            agent_run_ids=ids,
            guessed=[g.model_dump(mode="json") for g in found.guesses.guessed]
            if found
            else [],
            refusals=refusals(done.frame_refused),
            cases=done.cases.model_dump(mode="json") if done.cases else None,
            evaluation=done.evaluation.model_dump(mode="json")
            if done.evaluation
            else None,
            picks=None if picks is None else [p.model_dump(mode="json") for p in picks],
            baselines=[b.model_dump(mode="json") for b in baselines],
        )
        if found is None:
            return Finished()
        cr, guesses, calls = found.cr, found.guesses, found.calls
        swept = [
            Swept.model_validate(
                {**r, "question": guesses.labels.get(r["question"], r["question"])}
            )
            for r in done.swept
        ]
        await options.price(session, cr, row, swept)
        settled = guesses.settled or calls.settled
        if guesses.waits or calls.waits:
            reason = "guess_check" if guesses.waits else "close_call"
            await loop.reopen(session, cr, actor=LOGIQ, reason=reason)
        elif settled:
            await loop.settle(session, cr, actor=LOGIQ)
        return Finished(
            tuple(g.status for g in guesses.guessed),
            settled,
            calls.asked,
            calls.left_out,
        )


async def fail(started: Started, kind: str) -> None:
    """The job itself failed (the sandbox unreachable, a cancel): the row says so."""
    async with session_scope() as session:
        await simulations.finish(
            session,
            started.simulation_id,
            outcome="error",
            error_kind=kind,
            ended_at=datetime.now(UTC),
        )
