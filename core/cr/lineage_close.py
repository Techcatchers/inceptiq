"""ADR 0015 §6 at a close: the parents a follow-up's signed contract replaces. Split from
``lineage`` (which reads the CR page's views) so ``loop.close_signing`` can call it
without an import cycle."""

from core.cr import coverage
from core.cr.bundle import PACTIQ
from core.db import Session
from core.db.cr_rows import ContractRow, CrRow, NewEvent
from core.db.repos import contracts, crs
from core.lifecycle.machine import TERMINAL
from core.logging import get_logger

REPLACED = "contract_replaced"
log = get_logger("core.cr")


async def after_signed(session: Session, cr: CrRow, row: ContractRow) -> list[CrRow]:
    """§6 at ``row``'s close (``cr``'s version, just finalized): one
    ``contract_replaced`` on each parent version it inherits, with the systems it
    replaces; returns those parents now wholly replaced, locked, for
    ``loop.close_signing`` to move to ``superseded`` (lineage never imports the loop).
    It touches no other CR."""
    found = sorted(coverage.replacements(row), key=lambda r: r.cr)  # one lock order
    if not found:
        return []
    closed = await contracts.closed(session, cr.project_id)
    versions = {(c.cr_id, c.version): c for c in closed}
    out: list[CrRow] = []
    for r in found:
        parent = await crs.get_cr(session, r.cr, for_update=True)
        assert parent is not None  # noqa: S101 - its contract names it
        await crs.add_event(
            session,
            parent.org_id,
            parent.id,
            NewEvent(type=REPLACED, actor=PACTIQ, reason=r.reason, data=r.data),
        )
        version = r.data["version"]
        if not isinstance(version, int):  # pragma: no cover - replacements writes it
            continue
        mine = versions.get((r.cr, version))
        by = coverage.replaced_by(closed, r.cr, version)
        current = await contracts.current(session, parent.id)
        live = current is not None and current.version == version  # not reopened since
        if (
            mine
            and live
            and parent.status not in TERMINAL
            and coverage.wholly(mine, by)
        ):
            out.append(parent)
    log.info(
        "contract.replaced",
        cr_id=cr.id,
        outcome="ok",
        attrs={
            "systems": sum(
                len(r.data["systems"])
                for r in found
                if isinstance(r.data["systems"], list)
            ),
            "whole": len(out),
        },
    )
    return out
