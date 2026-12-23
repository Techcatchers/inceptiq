"""LOGIQ's Explorer eval (ADR 0007 §3, PRD 08): the agent under test, its 27 cases
(``explorer_set``) and its eight metrics, all code.

Each case's slices come from the real retrieval: its synthetic repo
(``fixtures/commission_repo`` or ``fixtures/sparks_repo``) is indexed by
``core.codetext`` and ranked by ``what_it_touches`` for the case's request, then capped
and delimited exactly as the explore job does. ``python -m evals.logiq.explorer`` writes ``explorer.evalset.json``;
a unit test checks the committed file still matches.

A case's expected reply is a JSON spec: ``planted`` (each ``{ref, gap}``: a
``code_conflict`` or ``code_gap`` on that slice, or on any of them when ``ref`` is a
list, asking about the gap's subject, ``explorer_set.SUBJECTS``, when ``gap`` is set), ``quiet`` (the code agrees or a
decision settles it), ``slices`` (each sent ref's line range) and ``numbers`` (those the
request, the card and the code show).
"""

import ast
import json
import sys
import tempfile
import uuid
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from core import codetext
from core.agents.logiq import agent
from core.agents.logiq.agent import Slice
from core.agents.logiq.schemas import (
    NUMBER,
    Ambiguity,
    ExplorerOutput,
    explorer_texts,
)
from core.agents.runtime.evaluation import metric_against
from core.agents.runtime.run import build, unfenced
from core.cr import explore_read
from core.cr.snapshot import System
from core.indexer import IndexedNode, is_test
from core.knowledge.impact import ImpactSymbol, what_it_touches
from evals.logiq.explorer_set import CASES, SUBJECTS, Case, Held
from evals.logiq.logiq import asks_about

HERE = Path(__file__).parent
REPO = HERE / "fixtures" / "commission_repo"
EVALSET = HERE / "explorer.evalset.json"
OBJECT = "acme/commission"
REPOS = {
    "commission": (REPO, OBJECT),
    "sparks": (HERE / "fixtures" / "sparks_repo", "acme/sparks"),
    "statements": (HERE / "fixtures" / "statements_repo", "acme/statements"),
}
"""Each case's fixture repo, by ``Case.repo``, and the repo name its slices carry."""
COMMIT = "f" * 40
PROMPT = agent.explorer_instruction()
root_agent = build(agent.EXPLORER, PROMPT.text)  # pyright: ignore[reportArgumentType]


def _nodes(tree: Path) -> list[IndexedNode]:
    """The fixture's files and functions, as the indexer records them (no CodeGraph)."""
    out: list[IndexedNode] = []
    for f in sorted(tree.rglob("*.py")):
        path, text = f.relative_to(tree).as_posix(), f.read_text()
        out.append(
            IndexedNode(
                path,
                "file",
                f.name,
                None,
                path,
                1,
                text.count("\n"),
                None,
                None,
                "python",
                is_test(path),
            )
        )
        for top in ast.parse(text).body:
            pairs = (
                [(top.name, n) for n in top.body if isinstance(n, ast.FunctionDef)]
                if isinstance(top, ast.ClassDef)
                else []
            )
            if isinstance(top, ast.FunctionDef):
                pairs = [("", top)]
            for cls, fn in pairs:
                qual = f"{cls}::{fn.name}" if cls else fn.name
                kind = "method" if cls else "function"
                end = fn.end_lineno or fn.lineno
                out.append(
                    IndexedNode(
                        f"{path}#{qual}",
                        "symbol",
                        fn.name,
                        kind,
                        path,
                        fn.lineno,
                        end,
                        None,
                        ast.get_docstring(fn),
                        "python",
                        is_test(path),
                    )
                )
    return out


async def _none(refs: Sequence[str]) -> list[ImpactSymbol]:
    del refs
    return []


def held_ambiguity(held: Held, request: str) -> Ambiguity:
    """A held question as the Clarifier would have raised it."""
    return Ambiguity.model_validate(
        {
            "detector": "several_readings",
            "phrase": request,
            "key": held.key,
            "scope": {},
            "question": held.question,
            "why": "The answer changes what gets built.",
            "blocking": True,
            "decides": held.decides,
            "options": [
                {"id": f"o{n}", "text": text} for n, text in enumerate(held.options)
            ],
        }
    )


def _card(case: Case) -> str:
    card = explore_read.card_text(
        None, [], list(case.decided), [(k, "") for k, _ in case.decided]
    )
    return explore_read.with_held(
        card, [held_ambiguity(h, case.request) for h in case.held]
    )


def stated(request: str, card: str, pieces: Sequence[Slice]) -> set[str]:
    """The numbers a reply may quote: the request's, the card's and the code's own
    lines (never the line-number prefixes or a commit)."""
    code = "\n".join(line for p in pieces for line in p.lines)
    return {n for text in (request, card, code) for n in NUMBER.findall(text)}


SYSTEM = System(
    connection_id=uuid.UUID(int=0),
    system="fixture",
    object=OBJECT,
    state="done",
    commit=COMMIT,
    error=None,
)


def _planted_ref(refs: dict[str, str], names: str | tuple[str, ...]) -> str | list[str]:
    """The planted slice's ref, or each of them when a question on any counts."""
    return refs[names] if isinstance(names, str) else [refs[n] for n in names]


async def _case(case: Case, text_db: Path, repo: str) -> dict[str, object]:
    found = await what_it_touches(
        text_db, case.request, _none, repo=repo, commit=COMMIT
    )
    system = SYSTEM.model_copy(update={"object": repo})
    pieces, _ = explore_read.slices([(system, found)])
    card = _card(case)
    message = agent.explorer_message(case.request, card, pieces)
    refs = {p.ref.rpartition("#")[2].rpartition("::")[2]: p.ref for p in pieces}
    spec = {
        "planted": [
            {"ref": _planted_ref(refs, names), "gap": gap}
            for names, gap in case.planted
        ],
        "quiet": case.quiet,
        "slices": {p.ref: [p.start_line, p.end_line] for p in pieces},
        "numbers": sorted(stated(case.request, card, pieces)),
        "held": {
            "ask": [h.key for h in case.held if not h.settled],
            "settled": [h.key for h in case.held if h.settled],
            "options": {
                h.key: [f"o{n}" for n in range(len(h.options))] for h in case.held
            },
        },
    }
    return {
        "eval_id": case.id,
        "conversation": [
            {
                "invocation_id": f"{case.id}-1",
                "user_content": {"role": "user", "parts": [{"text": message}]},
                "final_response": {
                    "role": "model",
                    "parts": [{"text": json.dumps(spec)}],
                },
            }
        ],
        "session_input": {
            "app_name": "logiq_explorer",
            "user_id": "eval-user",
            "state": {},
        },
    }


async def evalset() -> dict[str, object]:
    """The eval set, built from each case's fixture repo through the real retrieval."""
    with tempfile.TemporaryDirectory() as tmp:
        dbs: dict[str, Path] = {}
        for name, (tree, _) in REPOS.items():
            dbs[name] = Path(tmp) / f"{name}.db"
            codetext.build(tree, dbs[name], _nodes(tree))
        cases = [await _case(c, dbs[c.repo], REPOS[c.repo][1]) for c in CASES]
    return {
        "eval_set_id": "logiq_explorer",
        "name": "LOGIQ Explorer (ADR 0007)",
        "eval_cases": cases,
    }


# -- the metrics ---------------------------------------------------------------------


def _parse(reply: str) -> ExplorerOutput | None:
    try:
        return ExplorerOutput.model_validate_json(unfenced(reply))  # as run() parses it
    except ValidationError:
        return None


def _spec(expected: str) -> dict[str, object]:
    loaded: object = json.loads(expected or "{}")
    return loaded if isinstance(loaded, dict) else {}


def schema_valid(reply: str, expected: str) -> float:
    del expected
    return 1.0 if _parse(reply) else 0.0


def planted_ambiguity_recall(reply: str, expected: str) -> float:
    """The share of planted ambiguities asked: a ``code_conflict`` or ``code_gap`` on
    their slice, about the planted gap's subject when there is one (0.10.0: options
    set no engine rule, so the subject is the conflict's identity)."""
    planted = _spec(expected).get("planted") or []
    if not isinstance(planted, list) or not planted:
        return 1.0
    output = _parse(reply)
    if output is None:
        return 0.0
    hits = 0
    for item in planted:
        ref, gap = (
            (item.get("ref"), item.get("gap"))
            if isinstance(item, dict)
            else (None, None)
        )
        on = ref if isinstance(ref, list) else [ref]
        words = SUBJECTS.get(str(gap), ()) if gap is not None else None
        if any(
            a.ref in on
            and a.detector != explore_read.PREMISE
            and (words is None or asks_about(a, words))
            for a in output.ambiguities
        ):
            hits += 1
    return hits / len(planted)


def false_alarms(reply: str, expected: str) -> float:
    """1 when a case where the code agrees, or a decision settles it, draws at most one
    question."""
    if not _spec(expected).get("quiet"):
        return 1.0
    output = _parse(reply)
    return 1.0 if output and len(output.ambiguities) <= 1 else 0.0


def no_model_figures(reply: str, expected: str) -> float:
    output = _parse(reply)
    if output is None:
        return 0.0
    allowed = set(map(str, _spec(expected).get("numbers") or []))  # pyright: ignore[reportArgumentType]
    written = {n for t in explorer_texts(output) for n in NUMBER.findall(t)}
    return 0.0 if written - allowed else 1.0


def cites_real_lines(reply: str, expected: str) -> float:
    """1 when every cited ref was sent and every cited line is inside its slice."""
    output = _parse(reply)
    sent = _spec(expected).get("slices")
    if output is None or not isinstance(sent, dict):
        return 0.0
    cited = [(n.ref, n.lines) for n in output.notes] + [
        (a.ref, a.lines) for a in output.ambiguities
    ]
    cited += [(v.ref, v.lines) for v in output.held if v.ref is not None]
    for ref, lines in cited:
        span = sent.get(ref)
        if not isinstance(span, list) or not all(
            span[0] <= n <= span[1] for n in lines
        ):
            return 0.0
    return 1.0


def _unasked(output: ExplorerOutput, spec: dict[str, object]) -> set[str]:
    """The held keys the reply leaves unasked: a verdict not to ask that cites lines
    of a sent slice, as ``explore_read.judged`` takes it."""
    sent = spec.get("slices")
    spans = sent if isinstance(sent, dict) else {}
    out: set[str] = set()
    for v in output.held:
        span = spans.get(v.ref) if v.ref else None
        if (
            not v.ask
            and isinstance(span, list)
            and v.lines
            and all(span[0] <= n <= span[1] for n in v.lines)
        ):
            out.add(v.key)
    return out


def _held(expected: str, label: str) -> list[str]:
    held = _spec(expected).get("held")
    keys = held.get(label) if isinstance(held, dict) else None
    return [str(k) for k in keys] if isinstance(keys, list) else []


def held_asked(reply: str, expected: str) -> float:
    """The share of the held questions a person must answer that the reply still asks:
    one left unasked is a question nobody answers (LOGIQ 0.12.0's safety gate)."""
    wanted = _held(expected, "ask")
    if not wanted:
        return 1.0
    output = _parse(reply)
    if output is None:
        return 1.0  # an unreadable reply asks every held question (``judged``)
    unasked = _unasked(output, _spec(expected))
    return sum(k not in unasked for k in wanted) / len(wanted)


def held_settled(reply: str, expected: str) -> float:
    """The share of the held questions the code settles that the reply leaves unasked,
    citing the lines: what nobody is asked any more."""
    settled = _held(expected, "settled")
    if not settled:
        return 1.0
    output = _parse(reply)
    if output is None:
        return 0.0
    unasked = _unasked(output, _spec(expected))
    return sum(k in unasked for k in settled) / len(settled)


def options_explained(reply: str, expected: str) -> float:
    """LOGIQ 0.12.0: the share of the options a person sees that say what picking them
    means: the reply's own questions', and those of each held question it asks, whose
    lines its verdict writes. Each case gates at 0.75, set before the first run."""
    output = _parse(reply)
    if output is None:
        return 0.0
    explained = [bool(o.detail) for a in output.ambiguities for o in a.options]
    held = _spec(expected).get("held")
    ids = held.get("options") if isinstance(held, dict) else None
    unasked = _unasked(output, _spec(expected))
    verdicts = {v.key: {d.id for d in v.details} for v in output.held}
    for key, options in (ids or {}).items() if isinstance(ids, dict) else ():
        if key not in unasked and isinstance(options, list):
            explained += [o in verdicts.get(key, set()) for o in options]
    return sum(explained) / len(explained) if explained else 1.0


HELD_ASKED_MEAN = 0.95
HELD_SETTLED_MEAN = 0.75
"""LOGIQ 0.12.0's gates, set before its first run: a held question a person must answer
is almost never dropped, and most the code settles aren't asked."""


def held_cases(label: str, subset: int | None = None) -> set[str]:
    """The cases with a held question of ``label`` (``ask`` or ``settled``), among the
    first ``subset`` the run scored (the PR subset has none: the gate then skips)."""
    return {
        c.id
        for c in CASES[:subset]
        if any(h.settled == (label == "settled") for h in c.held)
    }


RECALL_MEAN = 0.8
"""ADR 0007 §3: planted-ambiguity recall is gated on the set's mean, not per case
(``explorer.test_config.json`` sets that case threshold to 0)."""


def planted_cases() -> set[str]:
    """The cases with a planted ambiguity: the recall mean is over these."""
    return {c.id for c in CASES if c.planted}


schema_valid_metric = metric_against(schema_valid)
planted_ambiguity_recall_metric = metric_against(planted_ambiguity_recall)
false_alarms_metric = metric_against(false_alarms)
no_model_figures_metric = metric_against(no_model_figures)
cites_real_lines_metric = metric_against(cites_real_lines)
held_asked_metric = metric_against(held_asked)
held_settled_metric = metric_against(held_settled)
options_explained_metric = metric_against(options_explained)


if __name__ == "__main__":
    import asyncio

    built = asyncio.run(evalset())
    EVALSET.write_text(json.dumps(built, indent=2, ensure_ascii=False) + "\n")
    sys.stdout.write(f"wrote {len(CASES)} cases to {EVALSET}\n")
