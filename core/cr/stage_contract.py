"""The stage's contract rows: a
version in sign-off, a stated rule waiting on its department, and done. Pure;
``core.cr.stage`` runs the rows in order."""

from core.cr import ratify, signed_view, signoff, simulate
from core.cr.bundle import Bundle
from core.cr.contract import SIGNING
from core.cr.contract_sign import open_to, signing
from core.cr.prototype.store import SIMULATES
from core.cr.question_states import DONE
from core.cr.schemas import CrStage, Unapproved
from core.cr.stage_base import (
    Ctx,
    button,
    is_involved,
    make,
    on_departments,
    on_owner,
    on_people,
)
from core.cr.stage_words import and_list, count
from core.db.cr_rows import ContractRow
from core.lifecycle.machine import TERMINAL

LATER = {
    "in_development": "In development",
    "verifying": "Verifying",
    "verified": "Verified",
    "released": "Released",
    "learned": "Released and learned from",
}
"""Row 19's detail past ``approved_for_dev``."""


def _signed_of(b: Bundle, row: ContractRow) -> tuple[int, int, list[str]]:
    """Signatures in, signers in all, and the names still to sign."""
    departments, people = signoff.waiting(b, row)
    total = len(row.signer_departments) + len(row.signer_people)
    names = [b.departments[d].name for d in departments if d in b.departments]
    names += [p.display_name for i in people if (p := b.people.get(i))]
    return total - len(departments) - len(people), total, names


def _stated(ctx: Ctx, row: ContractRow, unapproved: list[Unapproved]) -> CrStage:
    """Rows 16 and 17: a stated rule waits on its department."""
    v = row.version
    mine_ = [u for u in unapproved if ctx.caller in {p.id for p in u.asked}]
    first = (mine_ or unapproved)[0]
    named = first.department.name if first.department else "its department"
    if mine_:
        return make(
            "contract",
            "action",
            f"{ctx.owner_name} answered a {named} rule for you to approve",
            detail=f"{first.label} · contract v{v} closes once {named} approves it",
            action=button(
                f"Approve {count(len(mine_), 'stated rule')}",
                tab="foryou",
                at=f"question:{first.question_id}",
                primary=True,
            ),
        )
    signed, total, waiting = _signed_of(ctx.bundle, row)
    signatures = f"{signed} of {total} signed"
    if not waiting:
        signatures = "both signatures are in" if total == 2 else "every signature is in"
    whose = "a rule you stated" if ctx.owner else "a stated rule"
    return make(
        "contract",
        "waiting",
        f"Waiting on {named} to approve {whose}",
        detail=f"{first.label} · {signatures}",
        waits=on_departments(
            ctx.bundle, [first.department.id if first.department else None]
        ),
        action=button(f"Open contract v{v}", tab="contract", version=v)
        if ctx.owner
        else None,
    )


def stated_first(ctx: Ctx) -> CrStage | None:
    """Row 14b: the behaviour is ready, but a rule the requester
    stated still waits on its department, and no contract is built until every one
    is approved (``contract.waiting_on``): the department's people approve it, the
    owner waits, and nobody is offered Approve."""
    unapproved = ratify.unapproved(ctx.bundle)
    if not unapproved:
        return None
    mine_ = [u for u in unapproved if ctx.caller in {p.id for p in u.asked}]
    first = (mine_ or unapproved)[0]
    named = first.department.name if first.department else "its department"
    if mine_:
        return make(
            "approve",
            "action",
            f"{ctx.owner_name} answered a {named} rule for you to approve",
            detail=f"{first.label} · the contract is built once it's approved",
            action=button(
                f"Approve {count(len(mine_), 'stated rule')}",
                tab="foryou",
                at=f"question:{first.question_id}",
                primary=True,
            ),
        )
    names = list(dict.fromkeys(
        u.department.name if u.department else "its department" for u in unapproved
    ))  # fmt: skip
    rules = "rules" if len(unapproved) > 1 else "a rule"
    whose = f"{rules} you stated" if ctx.owner else f"{rules} the requester stated"
    after = (
        "you approve the behaviour after"
        if ctx.owner
        else "the contract is built after"
    )
    return make(
        "approve",
        "waiting",
        f"Waiting on {and_list(names)} to approve {whose}",
        detail=f"{and_list([u.label for u in unapproved])} · {after}",
        waits=on_departments(
            ctx.bundle, (u.department.id for u in unapproved if u.department)
        ),
        action=button("Review the simulation", tab="simulate") if ctx.owner else None,
    )


def contract(ctx: Ctx) -> CrStage | None:
    """Rows 15 to 18: a version in sign-off while the CR awaits approvals."""
    b, row = ctx.bundle, ctx.bundle.contract
    if row is None or row.status != SIGNING or b.cr.status != "awaiting_approvals":
        return None
    v = row.version
    signed, total, waiting = _signed_of(b, row)
    departments, people = signoff.waiting(b, row)
    left, own = open_to(b, ctx.caller) if signing(b) else ({}, False)
    if left or own:
        names = [b.departments[d].name for d in left if d in b.departments]
        parts = [f"You sign for {and_list(names)}"] if names else []
        return make(
            "contract",
            "action",
            f"Contract v{v} is ready for {and_list(names) if names else 'you'} to sign",
            detail=" · ".join([*parts, f"{signed} of {total} signed"]),
            since=row.created_at,
            lead="sent",
            agent="PACTIQ",
            action=button(
                f"Sign contract v{v}",
                tab="contract",
                at="sign",
                version=v,
                primary=True,
            ),
        )
    unapproved = ratify.unapproved(b)
    if unapproved:
        return _stated(ctx, row, unapproved)
    return make(
        "contract",
        "waiting",
        f"Waiting on {and_list(waiting) or 'the last signature'} to sign",
        detail=f"{signed} of {total} signed · contract v{v}",
        since=row.created_at,
        lead="sent",
        waits=on_departments(b, departments) + on_people(ctx, people),
        action=button(f"Open contract v{v}", tab="contract", version=v)
        if is_involved(ctx)
        else None,
    )


def done(ctx: Ctx) -> CrStage | None:
    """Row 19: approved for development or later."""
    b = ctx.bundle
    if b.cr.status not in DONE - TERMINAL and b.cr.status != "learned":
        return None
    row = b.contract
    if row is None:  # approved before the seeded path built contracts
        return make(
            "contract", "done", "Approved for development", since=b.cr.status_at
        )
    v = row.version
    label = f"Contract v{v} signed"
    if row.approved_alone:
        label = f"Contract v{v} approved by {ctx.owner_name} alone"
    detail = LATER.get(b.cr.status, "Approved for development")
    named = [
        b.departments[d].name
        for d in signoff.signed(b.events, row).departments
        if d in b.departments
    ]
    if b.cr.status == "approved_for_dev" and named:
        detail += f" · {and_list(sorted(named))} signed"
    return make(
        "contract",
        "done",
        label,
        detail=detail,
        since=b.cr.status_at,
        action=button(f"Open contract v{v}", tab="contract", version=v),
    )


def stale(ctx: Ctx) -> CrStage | None:
    """ADR 0015 §3: a contract closed since this CR simulated, so Approve and the close
    wait for PROTOLAB to run again with its cases. At ``simulate``: its own action,
    ``rerun_simulation``, which the web confirms in place and posts as PROTOLAB's
    re-run (never LOGIQ's ``run_again``); the owner's or an admin's primary; everyone else waits on the owner. After the simulation row, so a run in
    progress shows as running."""
    b = ctx.bundle
    held = signed_view.stale(b)
    if not held:
        return None
    crs = list(dict.fromkeys(x.cr for x in held))
    names, many = and_list(crs), len(crs) > 1
    verb, its = ("were", "their") if many else ("was", "its")
    since = max(x.closed_at for x in held)
    if ctx.steer:
        who = "you" if ctx.owner else "it"
        return make(
            "simulate",
            "action",
            f"{names} {verb} approved since {who} simulated",
            detail=f"Run again to include {its} cases · Approve waits until then",
            since=since,
            agent="PROTOLAB",
            action=button("Run again", "rerun_simulation", primary=True),
        )
    return make(
        "simulate",
        "waiting",
        f"Waiting on {ctx.owner_name} to run PROTOLAB again",
        detail=f"{names} {verb} approved since it simulated",
        since=since,
        agent="PROTOLAB",
        waits=on_owner(ctx),
    )


def _runs_finished(b: Bundle) -> tuple[int, int]:
    runs = b.simulation.runs if b.simulation else []
    ok = sum(1 for r in runs if isinstance(r, dict) and r.get("ok") is True)
    return ok, len(runs)


def unheld(ctx: Ctx) -> CrStage | None:
    """The current ``ok`` simulation finished but didn't hold (``simulate.unheld``):
    nothing to approve until PROTOLAB runs again. Run again (``rerun_simulation``) is
    the owner's or an admin's: on Simulate a secondary beside the card's own, elsewhere
    the primary. Everyone else waits on the
    owner. After the simulation row, so a run in progress shows as running."""
    b = ctx.bundle
    found = simulate.unheld(b)
    if found is None or b.cr.status not in SIMULATES or b.simulation is None:
        return None
    ok, total = _runs_finished(b)
    detail = (
        f"{ok} of {total} runs finished"
        if found.reason == "too_few_runs"
        else "No case had two runs agree"
    )
    tail = f"{detail} · {b.simulation.id}"
    since = b.simulation.ended_at
    if ctx.steer:
        return make(
            "simulate",
            "action",
            "The simulation didn't hold",
            detail=tail,
            since=since,
            lead="ended",
            agent="PROTOLAB",
            mark="unheld",
            action=button("Run again", "rerun_simulation", "simulate", primary=True),
        )
    return make(
        "simulate",
        "waiting",
        f"Waiting on {ctx.owner_name} to run the simulation again",
        detail=tail,
        since=since,
        lead="ended",
        agent="PROTOLAB",
        waits=on_owner(ctx),
    )
