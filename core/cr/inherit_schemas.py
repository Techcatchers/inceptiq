"""ADR 0015 §8's Simulate and Contract fields: the signed scenarios a simulation
ran again as regression cases, what a contract inherits from the baselines it replaces,
and the systems a later close replaced. Split from ``contract_schemas``, which is near
its cap. Every result is code's (``core.cr.prototype.inherited``), never a model's."""

from typing import Literal

from pydantic import AwareDatetime

from core.agents.protolab.schemas import Outputs
from core.cr.schemas import CrId, Schema

type InheritedResult = Literal["same", "changed"]


class SimInheritedOut(Schema):
    """An inherited case on Simulate: "From CR-1042's contract v2"."""

    cr: CrId
    version: int
    signed_id: str
    """Its scenario in the baseline's contract."""
    expected: Outputs
    """The signed outputs, beside the case's own figures."""
    result: InheritedResult | None
    """``changed`` when the picked to-be differs on any system it inherits; null
    while no system has a figure for it."""
    explained_by: list[str]
    """The params and decision labels the picked to-be trace uses that differ from the
    baseline; empty on ``changed`` reads "not explained by this request's decisions"
    (amber, never blocking)."""


class InheritedLeftOut(Schema):
    cr: CrId
    version: int
    title: str
    """The baseline CR's title."""
    signed_id: str
    reason: str
    """``schema_moved: <field>``, ``outputs_gone``, ``no_record`` or ``cap``."""


class InheritedScenario(Schema):
    id: str
    """The case's ID in this contract (``I-01``)."""
    signed_id: str
    """Its scenario in the baseline's contract: "Was S3 in CR-1042 v2"."""
    title: str
    """Its scenario's title, frozen with the case."""
    expected: Outputs
    """The signed figures, frozen with this version: the card never reads the pinned
    simulation for them."""
    result: InheritedResult | None
    explained_by: list[str]


class InheritsOut(Schema):
    """One system of a baseline version this contract re-asserts and, once it closes,
    replaces (§5, §6), frozen at build."""

    cr: CrId
    version: int
    title: str
    """The baseline CR's title."""
    closed_at: AwareDatetime
    """When the baseline's version closed."""
    system: str
    label: str
    approved_alone: bool
    """The baseline closed on its requester's approval alone: "CR-1042 was approved
    by its requester alone", and it brings no signer in."""
    scenarios: list[InheritedScenario]
    left_out: list[InheritedLeftOut]


class SimBaselineOut(Schema):
    """One system of a baseline version Simulate ran cases from: "ERPNext · CR-1042
    v2 · signed by Finance and Sales Ops"."""

    cr: CrId
    version: int
    title: str
    system: str
    system_label: str
    signed_by: list[str]
    """The names of the departments that signed it; empty when its requester approved
    it alone."""
    closed_at: AwareDatetime


class ReplacedByOut(Schema):
    """A system of this contract a later close replaced: its cells read ``not_run``,
    ``replaced`` ("Replaced by CR-1061 v1"), and act 6 skips it."""

    system: str
    cr: CrId
    version: int
    at: AwareDatetime
