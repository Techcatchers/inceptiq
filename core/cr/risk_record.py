"""Keeping a risk assessment (03 §2.3): the ``risk_assessment`` row, its log line, and
a "Risk is…" finding when the level moved. Shared by the CR loop's re-score and the
contract's (ADR 0012 §9); it imports neither."""

from core.cr.bundle import PACTIQ
from core.db import Session
from core.db.cr_rows import CrRow, NewEvent, NewRisk, RiskRow
from core.db.repos import crs
from core.logging import get_logger
from core.risk.rubric import Assessment

log = get_logger("core.cr")


def text(risk: Assessment) -> str:
    return f"Risk is {risk.rank} · {risk.level}, {risk.phase}."


async def record(
    session: Session,
    cr: CrRow,
    fingerprint: str,
    risk: Assessment,
    *,
    previous: RiskRow | None,
) -> None:
    """Store ``risk`` at ``fingerprint``; ``previous`` is the CR's latest row before."""
    await crs.add_risk(
        session,
        cr.org_id,
        cr.id,
        NewRisk(
            fingerprint=fingerprint,
            phase=risk.phase,
            impact=risk.impact,
            likelihood=risk.likelihood,
            level=risk.level,
            drivers=[d.model_dump() for d in risk.drivers],
            floors=[f.model_dump(mode="json") for f in risk.floors],
            unmeasured=list(risk.unmeasured),
            duration_estimate=risk.duration_estimate,
        ),
    )
    log.info(
        "risk.assessed",
        cr_id=cr.id,
        outcome="ok",
        attrs={"level": risk.level, "score": risk.score},
    )
    if previous is None or previous.level != risk.level:
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(
                type="finding",
                actor=PACTIQ,
                reason=text(risk),
                data={"kind": "risk", "text": text(risk)},
            ),
        )
