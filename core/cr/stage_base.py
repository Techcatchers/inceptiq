"""What every row of the stage shares (``core.cr.stage``): the
caller's context, the stage and button builders, and who counts as involved. Pure."""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from core.cr.bundle import Bundle
from core.cr.involved import involved, involves
from core.cr.schemas import (
    ActionTab,
    CrStage,
    Run,
    StageAction,
    StageAgent,
    StageMark,
    StageState,
    StageStep,
    StageStepOut,
    WaitsOn,
)
from core.cr.stage_words import name_of
from core.cr.tab_schemas import BehaviourOut, SimulatedBehaviourOut

STEPS: tuple[StageStep, ...] = ("understand", "simulate", "approve", "contract")
MARKS: dict[StageState, StageMark] = {
    "action": "turn",
    "running": "running",
    "waiting": "waiting",
    "failed": "failed",
    "done": "done",
}


@dataclass(frozen=True)
class Ctx:
    bundle: Bundle
    caller: uuid.UUID
    run: Run
    steer: bool
    """``may_steer``: the owner or an admin, for Try again and Stop only."""
    approvable: BehaviourOut | SimulatedBehaviourOut | None
    """``simulate.approvable``, read once per stage."""

    @property
    def owner(self) -> bool:
        return self.caller == self.bundle.cr.owner_id

    @property
    def owner_name(self) -> str:
        return name_of(self.bundle, self.bundle.cr.owner_id, self.caller)


YOU = WaitsOn(kind="you", id=None, name="you")


def needs_you(action: StageAction | None) -> bool:
    """The next step is the caller's: a primary that isn't Stop (the web's rule until
    26 Nov, now the server's)."""
    return action is not None and action.primary and action.kind != "stop"


def make(  # noqa: PLR0913 - the stage's fields, by name
    step: StageStep,
    state: StageState,
    label: str,
    *,
    detail: str | None = None,
    since: datetime | None = None,
    agent: StageAgent | None = None,
    action: StageAction | None = None,
    secondary: StageAction | None = None,
    mark: StageMark | None = None,
    lead: str | None = None,
    waits: Sequence[WaitsOn] = (),
) -> CrStage:
    """``mark`` defaults from ``state`` (a stopped stage is ``closed`` unless named);
    ``lead`` is dropped when there is no ``since``. ``waiting_on`` is ``you`` on the
    caller's turn, the agent while it runs, else ``waits``."""
    waiting_on = list(waits)
    if state == "action" or needs_you(action):
        waiting_on = [YOU]
    elif state == "running" and agent is not None:
        waiting_on = [WaitsOn(kind="agent", id=None, name=agent)]
    at = STEPS.index(step)
    states: list[Literal["done", "current", "ahead"]] = [
        "done" if i < at else "current" if i == at else "ahead"
        for i in range(len(STEPS))
    ]
    return CrStage(
        step=step,
        state=state,
        label=label,
        mark=mark or MARKS.get(state, "closed"),
        detail=detail,
        since=since,
        since_lead=lead if since is not None else None,
        agent=agent,
        action=action,
        secondary=secondary,
        steps=[
            StageStepOut(key=k, state=s) for k, s in zip(STEPS, states, strict=True)
        ],
        waiting_on=waiting_on,
    )


def on_people(ctx: Ctx, people: Iterable[uuid.UUID]) -> list[WaitsOn]:
    """Each person once, ``you`` for the caller."""
    return [
        YOU
        if p == ctx.caller
        else WaitsOn(kind="person", id=p, name=name_of(ctx.bundle, p, ctx.caller))
        for p in dict.fromkeys(people)
    ]


def on_departments(b: Bundle, ids: Iterable[uuid.UUID | None]) -> list[WaitsOn]:
    """Each named department once; one gone is left out."""
    return [
        WaitsOn(kind="department", id=d, name=b.departments[d].name)
        for d in dict.fromkeys(ids)
        if d is not None and d in b.departments
    ]


def on_owner(ctx: Ctx) -> list[WaitsOn]:
    return on_people(ctx, [ctx.bundle.cr.owner_id])


def button(
    label: str,
    kind: Literal[
        "open", "retry", "run_again", "rerun_simulation", "edit", "stop", "unarchive"
    ] = "open",
    tab: ActionTab | None = None,
    *,
    at: str | None = None,
    version: int | None = None,
    primary: bool = False,
) -> StageAction:
    return StageAction(
        label=label,
        kind=kind,
        tab=tab,
        at=at,
        contract_version=version,
        primary=primary,
    )


def is_involved(ctx: Ctx) -> bool:
    """The owner, anyone asked or assigned, a frozen signer (a tagged person, or in a
    signer department), or a member of a department the CR involves."""
    b, me = ctx.bundle, ctx.bundle.people.get(ctx.caller)
    if ctx.owner or any(ctx.caller in q.routed_to for q in b.questions):
        return True
    row = b.contract
    if row is not None and (
        ctx.caller in row.signer_people
        or (me and set(me.departments) & set(row.signer_departments))
    ):
        return True
    return involves(involved(b, None), ctx.caller)
