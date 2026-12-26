"""PROTOLAB's agents (ADR 0012 §3, §12, PRD 14 §1), each one structured reply with no
tools: the **Frame** on ``workhorse`` (what a record is, the outputs, the params with
their sources, the records, the scenarios, any proposed structure), then the **Logic**.
With ``TWO_RUNS`` (§12, on since 0.6.0): two generators, Run 1 on ``workhorse`` and
Run 2 on ``crosscheck``, each one Logic per system, Run 2's own **Cases** against Run
1's skeleton, and the blind **Evaluator**. Without it (old rows, the eval's control),
k = 3 independent derivations of each system's as-is and to-be code, two on
``workhorse`` and one on ``crosscheck``. No ADK import: the runtime builds them.

Everything they read is data, delimited with its source (PRD 14 §8): the request, the
card, decisions and questions, code slices, formulas and line item names, a connected
database's table list, a signed contract's skeleton, and records. **Rows read from a
database never reach either:** the Frame sees the tables only, and a Logic prompt drops
every read record (``READ_ID``). Nor does a signed contract's record or figure: the
Frame's ``<signed>`` block holds its skeleton only (ADR 0015 §4).
A tag inside any of it is escaped, so it can't close a delimiter early.
"""

import html
import json
import re
from collections.abc import Iterable

from core.agents import prompts
from core.agents.protolab.case_schemas import MAX_CASE_SCENARIOS, Cases
from core.agents.protolab.eval_schemas import (
    MAX_REASON,
    MAX_SIDE_SCENARIOS,
    EvalInput,
    Evaluation,
)
from core.agents.protolab.inputs import Inputs, Piece, Signed, SystemIn
from core.agents.protolab.schemas import (
    INHERITED_ID,
    MAX_CASE_RECORDS,
    MAX_GENERATED,
    MAX_TRACE,
    MAX_WHEN,
    READ_ID,
    Frame,
    K,
    Logic,
)
from core.agents.protolab.structure import MAX_LABEL
from core.agents.runtime.run import AgentSpec

VERSION = "0.7.6"
TWO_RUNS = True
"""ADR 0012 §12's switch: two generators and their own cases in place of k = 3, on
since 0.6.0 (§12.14 row 7). The eval
picks a mode per run (``IQ_EVAL_TWO_RUNS=0`` for k = 3), never by fallback."""
GENERATORS = ("workhorse", "crosscheck")
"""Run 1's alias and Run 2's (§12.3)."""
FRAME_CAPS = {"workhorse": 16_000, "crosscheck": 64_000}
FRAMES = {
    model: AgentSpec(
        name="protolab_frame",
        version=VERSION,
        model=model,
        output_schema=Frame,
        max_output_tokens=FRAME_CAPS[model],
    )
    for model in GENERATORS
}
"""The Frame on each generator: Run 2's writes the skeleton only when Run 1's was
refused twice (§12.4's swap)."""
FRAME = FRAMES["workhorse"]
LOGIC_MODELS = ("workhorse", "workhorse", "crosscheck")
"""The k runs' aliases (§4): two on the workhorse, one on an independent model."""
LOGIC_CAPS = {"workhorse": 12_000, "crosscheck": 64_000}
"""Each alias's reply cap, Cases' too. ``crosscheck`` (Gemini) counts its thinking in
the cap: at 12,000 it thought to the end and replied nothing, twice (CR-1048); Gemini 4
Neon used 31,839 of 32,000 on CR-1064, then lost Run 2 to the cap twice."""
LOGIC = tuple(
    AgentSpec(
        name="protolab_logic",
        version=VERSION,
        model=model,
        output_schema=Logic,
        max_output_tokens=LOGIC_CAPS[model],
    )
    for model in LOGIC_MODELS
)
assert len(LOGIC) == K  # noqa: S101 - one spec per run
TWO_LOGIC = (LOGIC[0], LOGIC[-1])
"""Two runs' Logic (§12.2): Run 1 on ``workhorse``, Run 2 on ``crosscheck``."""
CASES = {
    model: AgentSpec(
        name="protolab_cases",
        version=VERSION,
        model=model,
        output_schema=Cases,
        max_output_tokens=LOGIC_CAPS[model],
    )
    for model in GENERATORS
}
"""Run 2's cases, on generator 2; on generator 1 after the frame swap (§12.4)."""
EVALUATOR = "evaluator"
"""Never the same model as either generator (§12.3)."""
EVALUATE = AgentSpec(
    name="protolab_evaluate",
    version=VERSION,
    model=EVALUATOR,
    output_schema=Evaluation,
    max_output_tokens=32_000,  # as crosscheck's: its thinking counts in the cap
)
"""The blind evaluator (§12.5, §12.6): two calls per simulation, the labels swapped."""
_TAGS = "request|card|decision|question|bound|kept|tables|signed|system|slice|line_item|frame|problems"
_TAG = re.compile(rf"<(/?)({_TAGS})", re.IGNORECASE)
_ESCAPED = re.compile(rf"&lt;(/?)({_TAGS})", re.IGNORECASE)
_EVAL_TAG = re.compile(r"<(/?)(evaluation_input)", re.IGNORECASE)
"""The evaluator's own block, escaped on its message alone: ``_TAGS`` stays k = 3's."""
# The sandbox's allow-list, as the prompt names it (core.sandbox holds the list; only
# the simulate job may import it, and a test keeps the two equal).
IMPORTS = (
    "collections, dataclasses, datetime, decimal, fractions, functools, itertools, "
    "json, math, re, statistics, typing"
)


CODES_IDS = (READ_ID, INHERITED_ID)
"""Record ID prefixes only code writes, and no prompt shows."""


def data(text: str) -> str:
    """Text from a request, a repo, a model or a record: no tag in it can open or
    close one of ours."""
    return _TAG.sub(r"&lt;\1\2", text)


def undata(text: str) -> str:
    """``data`` undone once, for a person to read: only its ``&lt;`` before one of our
    tags; any other entity stays as written."""
    return _ESCAPED.sub(r"<\1\2", text)


def _attrs(pairs: Iterable[tuple[str, str | None]]) -> str:
    return " ".join(
        f'{name}="{html.escape(value, quote=True)}"'
        for name, value in pairs
        if value is not None
    )


def _piece(piece: Piece, commit: str) -> str:
    if piece.module is None:
        attrs = _attrs((("ref", piece.ref), ("path", piece.path), ("commit", commit)))
        return f"<slice {attrs}>\n{data(piece.text())}\n</slice>"
    attrs = _attrs(
        (
            ("ref", piece.ref),
            ("model", piece.model),
            ("module", piece.module),
            ("name", piece.name),
            ("format", piece.format),
            ("applies_to", ", ".join(piece.applies_to) or None),
        )
    )
    return f"<line_item {attrs}>\n{data(piece.text())}\n</line_item>"


def system_text(system: SystemIn) -> str:
    ref = system.ref
    attrs = _attrs(
        (
            ("id", ref.id),
            ("kind", ref.kind),
            ("label", ref.label),
            ("data_model", "true" if system.data_model else None),
        )
    )
    pieces = "\n".join(_piece(p, ref.commit) for p in system.pieces)
    return f"<system {attrs}>\n{pieces}\n</system>"


def _json(value: object) -> str:
    return data(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _context(inputs: Inputs) -> list[str]:
    """The request, the card, the decisions in force and the open questions."""
    parts = [
        f"<request>\n{data(inputs.request)}\n</request>",
        f"<card>\n{data(inputs.card)}\n</card>",
    ]
    for d in inputs.decisions:
        body = {"question": d.question, "value": d.value, "options": dict(d.options)}
        attrs = _attrs((("label", d.label), ("key", d.key)))
        parts.append(f"<decision {attrs}>\n{_json(body)}\n</decision>")
    for q in inputs.questions:
        body = {"question": q.text, "options": dict(q.options)}
        parts.append(
            f"<question {_attrs((('label', q.label),))}>\n{_json(body)}\n</question>"
        )
    return parts


def frame_instruction() -> prompts.Prompt:
    return prompts.render(
        "protolab",
        "frame",
        max_records=str(MAX_GENERATED),
        schema=json.dumps(Frame.model_json_schema()),
    )


def _signed(signed: Signed) -> str:
    """A signed contract's skeleton (ADR 0015 §4, check 10): its record schema, outputs
    and params with their values and whether it decided each; never a record, a row, a
    figure it signed or a param's source (that CR's labels and quotes)."""
    body = {
        "record_schema": signed.record_schema.model_dump(mode="json"),
        "outputs": [o.model_dump(mode="json") for o in signed.outputs],
        "params": [
            {"name": p.name, "value": p.value, "decided": p.decided}
            for p in signed.params
        ],
    }
    attrs = _attrs((("contract", signed.contract),))
    return f"<signed {attrs}>\n{_json(body)}\n</signed>"


def frame_message(inputs: Inputs) -> str:
    """What the Frame reads, every part delimited as data with its source."""
    parts = _context(inputs)
    bound = [p.model_dump(mode="json") for p in inputs.bound]
    parts.append(f"<bound>\n{_json(bound)}\n</bound>")
    if inputs.kept:
        parts.append(f"<kept>\n{_json(list(inputs.kept))}\n</kept>")
    if inputs.tables:
        hidden = {"sample", "marked", "suggested"}  # never a row; marks stay ours
        sent = [t.model_dump(mode="json", exclude=hidden) for t in inputs.tables]
        parts.append(f"<tables>\n{_json(sent)}\n</tables>")
    parts += [_signed(s) for s in inputs.signed]
    parts += [system_text(s) for s in inputs.systems]
    return "\n\n".join(parts)


def logic_instruction() -> prompts.Prompt:
    return prompts.render(
        "protolab",
        "logic",
        imports=IMPORTS,
        max_trace=str(MAX_TRACE),
        max_label=str(MAX_LABEL),
        max_when=str(MAX_WHEN),
        schema=json.dumps(Logic.model_json_schema()),
    )


def _shown_frame(frame: Frame) -> dict[str, object]:
    """Rows read from a database (§3a) and inherited cases (ADR 0015 §4) never reach a
    model: the same rule as ``core.cr.prototype.derive.without_rows``."""
    shown = frame.model_dump(mode="json")
    shown["records"] = [
        r for r in frame.records if not str(r.get("id")).startswith(CODES_IDS)
    ]
    if any(s.id.startswith(INHERITED_ID) for s in frame.scenarios):
        shown["scenarios"] = [
            s.model_dump(mode="json")
            for s in frame.scenarios
            if not s.id.startswith(INHERITED_ID)
        ]
    return shown


def logic_message(inputs: Inputs, frame: Frame, system: SystemIn) -> str:
    """What one Logic run reads: the request and its decisions, the accepted frame
    (model-written, so data too) and one system's slices or line items."""
    parts = _context(inputs)
    parts.append(f"<frame>\n{_json(_shown_frame(frame))}\n</frame>")
    parts.append(system_text(system))
    return "\n\n".join(parts)


def cases_instruction() -> prompts.Prompt:
    return prompts.render(
        "protolab",
        "cases",
        max_label=str(MAX_LABEL),
        max_records=str(MAX_CASE_RECORDS),
        max_scenarios=str(MAX_CASE_SCENARIOS),
        schema=json.dumps(Cases.model_json_schema()),
    )


def cases_message(inputs: Inputs, frame: Frame) -> str:
    """What Run 2's cases read (§12.4): the request and its decisions, Run 1's accepted
    frame (no read row) and every system's slices or line items."""
    parts = _context(inputs)
    parts.append(f"<frame>\n{_json(_shown_frame(frame))}\n</frame>")
    parts += [system_text(s) for s in inputs.systems]
    return "\n\n".join(parts)


def evaluate_instruction() -> prompts.Prompt:
    return prompts.render(
        "protolab",
        "evaluate",
        max_reason=str(MAX_REASON),
        max_scenarios=str(MAX_SIDE_SCENARIOS),
        schema=json.dumps(Evaluation.model_json_schema()),
    )


def evaluate_message(given: EvalInput) -> str:
    """What the evaluator reads (§12.5): code's ``EvalInput`` as one delimited JSON
    block, every tag in it escaped."""
    body = _EVAL_TAG.sub(r"&lt;\1\2", _json(given.model_dump(mode="json")))
    return f"<evaluation_input>\n{body}\n</evaluation_input>"
