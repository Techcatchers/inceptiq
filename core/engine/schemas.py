"""The payout engine's inputs and outputs (ADR 0004 §6). Money is integer cents, rates
are basis points, and every model is frozen and rejects negatives. ``compute`` is in
``payout.py``."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt


class Value(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Policy(Value):
    version: str
    effective_from: date
    rate_bp: NonNegativeInt


class Credit(Value):
    id: str
    amount_cents: NonNegativeInt
    kind: Literal["applied", "on_account"]
    tagged_to_deal: bool
    posted_on: date | None = None
    """When it was posted. Required for a counted credit once the scenario has a
    ``paid_on``: posted after the payout, it is flagged, not netted (S9)."""


class Deal(Value):
    id: str
    rep_id: str
    booked_on: date
    closed_on: date
    amount_cents: NonNegativeInt
    amended_on: date | None = None
    amended_amount_cents: NonNegativeInt | None = None
    credits: list[Credit] = Field(default_factory=list[Credit])


class RepQuarter(Value):
    quota_cents: NonNegativeInt
    attained_before_cents: NonNegativeInt


class Scenario(Value):
    """One engine input: a deal, the policies in force, and the rep's quarter when a
    threshold rule needs it."""

    deal: Deal
    policies: list[Policy]
    rep_quarter: RepQuarter | None = None
    paid_on: date | None = None
    """When the commission was paid; null before the payout (no credit is late)."""


class Rules(Value):
    """One reading of the requirement, as data: what a decision or an option sets."""

    policy_by: Literal["booking", "close"]
    amount: Literal["original", "amended"]
    credits: Literal["none", "applied", "applied_and_tagged"]
    threshold: Literal["none", "accelerator", "cap"]
    threshold_bp: NonNegativeInt = 10_000
    """Where the threshold sits, as a share of quota: 10,000 is 100%."""
    multiplier_bp: NonNegativeInt = 15_000
    """The accelerator's rate multiplier: 15,000 is 1.5x."""


type StepName = Literal["policy", "amount", "basis", "commission", "threshold", "flag"]
type Flag = Literal[
    "credits_exceed_amount", "amended_after_close", "credit_after_payout"
]


class Step(Value):
    """One line of "how it's computed" (FR-16): what the step produced and what it read.
    The web formats the figures; the engine never writes prose."""

    name: StepName
    cents: NonNegativeInt | None = None
    """The amount, the basis or the commission; for ``threshold``, the basis above it."""
    bp: NonNegativeInt | None = None
    """The rate the step used; for ``threshold``, the multiplier (0 for a cap)."""
    effect_cents: int | None = None
    """``threshold`` only, signed: the money the threshold added (+, an accelerator) or
    held back (-, a cap). ``payout_cents`` is the commission's ``cents`` plus this."""
    refs: list[str] = Field(default_factory=list[str])
    """What it read: a policy version, a deal ID, credit IDs, or the flag raised."""


class Payout(Value):
    model_config = ConfigDict(
        frozen=True, extra="forbid", json_schema_serialization_defaults_required=True
    )
    policy_version: str
    basis_cents: NonNegativeInt
    rate_bp: NonNegativeInt
    payout_cents: NonNegativeInt
    steps: list[Step]
    flags: list[Flag]
    variance_cents: NonNegativeInt = 0
    """What the late credits would have taken off the payout: flagged, never clawed
    back. Zero with no ``credit_after_payout`` flag."""
