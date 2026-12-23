"""What the department and business-user repositories return (ADR 0014 §1, §6)."""

import uuid
from typing import Literal

from pydantic import AwareDatetime

from core.db.rows import Role, Row


class Department(Row):
    id: uuid.UUID
    name: str


class Membership(Row):
    """One of a business user's departments, and whether they sign off for it."""

    department: Department
    signs_off: bool


class BusinessUser(Row):
    """A project's business user: a person, by ``login``, in one or more departments.
    ``app_role`` is null until their first sign-in."""

    id: uuid.UUID
    project_id: uuid.UUID
    person_id: uuid.UUID
    display_name: str
    login: str
    app_role: Role | None
    last_seen_at: AwareDatetime | None
    departments: list[Membership]


type Verdict = Literal["department", "none", "ambiguous"]


class AreaPick(Row):
    """LOGIQ's Matcher's cached pick for one area of a project (ADR 0014 §2), valid
    while ``names_hash`` matches the project's candidate departments."""

    area: str
    names_hash: str
    verdict: Verdict
    department_id: uuid.UUID | None
