"""The owner's approval of the behaviour (ADR 0012 §8.2), as the CR page, Simulate and
the stage read it. Pure: a ``Bundle`` in. Here, below ``views`` and ``simulate``, so
both read it and ``stage`` sits between them."""

from core.cr.bundle import Bundle, person_ref
from core.cr.schemas import Approval
from core.db.cr_rows import ExampleRow


def seeded(bundle: Bundle) -> list[ExampleRow]:
    """The engine's normal examples: with none (kept records aside), the behaviour is
    the simulation's, as ``simulate.approvable`` reads it."""
    return [e for e in bundle.examples if e.kind == "normal"]


def approval(bundle: Bundle) -> Approval | None:
    """The owner's approval of the behaviour, if it is for the current fingerprint and,
    on a CR with no examples, for the current simulation (ADR 0012 §8.2)."""
    for event in reversed(bundle.events):
        if event.type == "behaviour_approved":
            fp = str(event.data.get("fingerprint", ""))
            sim = None if seeded(bundle) else bundle.simulation
            pinned = sim.id if sim else None
            if fp != bundle.cr.fingerprint or (
                not seeded(bundle) and event.data.get("simulation_id") != pinned
            ):
                return None
            owner = person_ref(bundle.owner)
            return Approval(by=owner, at=event.at, fingerprint=fp, simulation_id=pinned)
    return None
