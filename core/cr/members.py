"""A CR's people and departments as routing reads them (ADR 0014 §1, §3): the project's
business users as routing ``Holder``s, and a stored department as routing's ``Dept``."""

import uuid
from collections.abc import Sequence

from core.cr.bundle import Bundle
from core.db.rows import Member
from core.risk.routing import Dept, Holder


def dept(bundle: Bundle, department_id: uuid.UUID | None) -> Dept | None:
    """A department as routing names it."""
    found = bundle.departments.get(department_id) if department_id else None
    return Dept(id=found.id, name=found.name) if found else None


def holders(people: Sequence[Member]) -> list[Holder]:
    """The project's business users as routing reads them."""
    return [
        Holder(
            id=p.id,
            departments=frozenset(p.departments),
            signs_off=frozenset(p.signs_off),
            name=p.display_name,
        )
        for p in people
        if p.departments
    ]
