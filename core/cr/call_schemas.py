"""One model call on the Timeline, for admins: what it read, by
reference, and what it returned, as stored. Every field is rebuilt from rows already
kept: no prompt or reply text is stored (only ``prompt_hash``), and none is here. No
source text beyond what Simulate shows (a Logic run's program and draft), and never a
connected database's row."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, JsonValue

from core.cr.schemas import Schema


class CallInfo(Schema):
    id: uuid.UUID
    agent: str
    """``LOGIQ``, ``LOGIQ.titler``, ``LOGIQ.linker``, ``PROTOLAB``."""
    version: str
    alias: str
    """The ``config/models.yaml`` alias, never a provider's model ID."""
    prompt_hash: str | None
    purpose: str | None
    """As recorded, else inferred for a row before 25 Nov where the ledger says it
    (the agent, the evaluator's alias, a simulation's first call); null otherwise."""
    run: int | None
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    timed: bool
    tries: int
    refusals: int
    outcome: str | None
    error_kind: str | None
    tokens_in: int
    tokens_out: int
    cost_microusd: int


class SliceRef(Schema):
    """A function's lines or a line item, by reference: never its text."""

    ref: str
    system: str | None
    """The system's ID or object, when the ledger says which."""
    path: str | None
    start_line: int | None


class SystemRead(Schema):
    id: str
    label: str
    kind: str
    """``code``, ``planning`` or ``database``."""
    commit: str | None
    """A repo's commit, a planning model's version."""


class DecisionIn(Schema):
    """A decision the frame bound to a param: what PROTOLAB's prompts hold of it."""

    label: str
    """``D3``."""
    param: str
    value: JsonValue
    """As the frame bound it."""


class ParamIn(Schema):
    name: str
    value: JsonValue
    source: JsonValue
    """As the frame stored it: ``{kind: decision|cite|contract|assumed|…}``."""


class CaseRef(Schema):
    id: str
    title: str


class CallInput(Schema):
    """Only what the call's own prompt held, by purpose (``call_detail``'s builders
    mirror each prompt builder's arguments)."""

    request: str
    """The request's words when the call ran."""
    edited_since: bool
    replies: int | None
    """The owner's replies the prompt held, a count; null where it holds none
    (the Titler, PROTOLAB)."""
    decisions: list[DecisionIn]
    """PROTOLAB: the decisions its frame bound to params; empty for LOGIQ's calls,
    whose prompts hold none."""
    params: list[ParamIn] | None
    """PROTOLAB after its frame: the frame's params."""
    frame_of: str | None
    """The simulation whose frame the call read: its own, or for a re-derivation
    (act 6) the signed contract's."""
    systems: list[SystemRead]
    """The systems, repos or models it read (the Linker: the maps it was sent)."""
    slices: list[SliceRef]
    """The functions and line items it was sent, by reference; empty for the
    Linker, which reads maps, and the Titler."""
    records: int | None
    """PROTOLAB after its frame: the records its prompt held (rows read from a
    connected database never reach a model, so never counted), a count only."""
    cases: list[CaseRef] | None
    """A Logic call: the scenarios its run ran on that its prompt held (inherited
    ``I-`` cases never reach a model)."""


type Missing = Literal["not_recorded", "not_stored", "refused", "failed", "running"]


class CallDetail(Schema):
    call: CallInfo
    simulation_id: str | None
    input: CallInput
    output: JsonValue | None
    """The parsed result stored for ``call.purpose``: ``frame`` the frame (rows read
    from a connected database left out); ``cases`` Run 2's accepted cases; ``logic``
    the run's ``{ok, logic: [per system]}``; ``evaluate`` that order's scores and
    reasons; ``read`` ``{text, understood, questions}``; ``explore`` ``{notes,
    questions}``; ``link`` ``{state, systems}``; ``title`` ``{title}``."""
    missing: Missing | None
    """Why ``output`` is null: ``not_recorded``, a row before 25 Nov whose purpose
    the ledger can't tell ("not recorded for runs before 25 Nov"); ``not_stored``,
    nothing kept for it (a re-derivation's call); ``refused`` or ``failed``, the
    call's own outcome; ``running``."""
    refused: list[str] | None
    """That call's refusal problems as stored, for every call: the stored piece's
    where it keeps them (PROTOLAB's frame ``simulation.refusals``, the cases' or the
    run's failures, code's lines), else the call's own (``agent_run.refused``, from
    25 Nov: each refused reply's problems, the last one's too, PROTOLAB's as plain
    lines). They can quote the model's reply, which is why only admins open a call.
    Null when none were kept."""
