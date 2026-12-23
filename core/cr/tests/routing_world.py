"""CR-1042 with the repositories in memory, for requester-first routing (ADR 0010):
LOGIQ's four rule questions (their areas have a department pick) plus one intent
question (its area has none), and the departments the composer picked. No database, no
network."""

import json
import uuid
from collections.abc import Sequence
from typing import cast

import pytest

from core import queue
from core.agents.logiq.tests.cr1042 import REPLY, TEXT
from core.agents.testing import scripted
from core.cr import intake
from core.cr.schemas import MentionIn
from core.cr.tests.fixture import DEPTS, dept_ids, person
from core.cr.tests.store import Store
from core.cr.understand import understand
from core.db import Session
from core.db.cr_rows import ExampleRow
from core.db.rows import Member, Project
from synthetic import cr1042

NO_SESSION = cast("Session", None)
ORG = uuid.uuid4()
PROJECT = Project(id=uuid.uuid4(), slug="comp", name="Comp")
SOFIA = person("sofia")
LENA = person("lena", "Finance")
AISHA = person("aisha", "Sales Ops")
TOMAS = person("tomas", "Finance")
PRIYA = person("priya", "Finance")
FINANCE = ("Finance",)
INTENT: dict[str, object] = {
    "detector": "several_readings",
    "phrase": "from next quarter",
    "key": "comp.scope",
    "scope": {},
    "question": "Is this a change to the plan, or a question about it?",
    "why": "A question changes nothing.",
    "blocking": True,
    "decides": "intent",
    "options": [
        {"id": "change", "text": "A change"},
        {"id": "question", "text": "A question"},
    ],
}
AMBIGUITIES = cast("list[dict[str, object]]", REPLY["ambiguities"])
JSON = json.dumps(REPLY | {"ambiguities": [*AMBIGUITIES, INTENT]})


def make_store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA, LENA, AISHA, TOMAS, PRIYA])
    memory.examples = [
        ExampleRow.model_validate(e | {"project_id": str(PROJECT.id)})
        for e in cr1042.examples()
    ]
    memory.install(monkeypatch)

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    monkeypatch.setattr(queue, "enqueue", enqueue)
    return memory


async def understood(
    monkeypatch: pytest.MonkeyPatch, names: Sequence[str] = (), text: str = TEXT
) -> str:
    """A CR submitted with the named departments picked, after LOGIQ's first run."""
    cr, _ = await intake.submit(
        NO_SESSION,
        ORG,
        PROJECT,
        SOFIA,
        text,
        None,
        auto_route_departments=dept_ids(names),
    )
    with scripted(monkeypatch, [JSON]):
        await understand(cr_id=cr.id)
    return cr.id


def qid(store: Store, cr_id: str, key: str) -> str:
    return next(
        q.id for q in store.questions.values() if q.key == key and q.cr_id == cr_id
    )


def to(names: Sequence[str]) -> MentionIn:
    """The first named department, as the picker sends it (an Ask or a mention)."""
    return MentionIn(department_id=dept_ids(names)[0])


def who(member: Member) -> MentionIn:
    """A person, as the picker sends them."""
    return MentionIn(person_id=member.id)


def routes(
    store: Store, cr_id: str
) -> dict[str, tuple[str, str | None, list[uuid.UUID]]]:
    """Each question's status, its department's name (``None``: the requester's) and
    who it's routed to."""
    names = {d.id: d.name for d in DEPTS.values()}
    return {
        q.key: (
            q.status,
            names.get(q.department_id) if q.department_id else None,
            q.routed_to,
        )
        for q in store.questions.values()
        if q.cr_id == cr_id
    }
