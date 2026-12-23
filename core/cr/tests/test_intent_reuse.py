"""Intent is the requester's, for this CR alone (ADR 0010 decision 2): an intent question
is never answered by another CR's decision, and the Clarifier can't take the Explorer's
premise key. On 25 Nov, CR-1063, CR-1066 and CR-1070's intent questions, keyed
``request.premise``, were all answered by CR-1062's premise decision."""

import json
import uuid
from typing import cast

import pytest

from core.agents.logiq.tests.cr1042 import JSON, TEXT
from core.agents.testing import scripted
from core.cr import intake
from core.cr.asking import INTENT_KEY, PREMISE_KEY
from core.cr.tests.fixture import DEPTS, NAMES, dept_ids, person
from core.cr.tests.store import Store
from core.cr.understand import understand
from core.db import Session
from core.db.cr_rows import NewDecision
from core.db.rows import Project

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked
NO_SESSION = cast("Session", None)
ORG = uuid.uuid4()
PROJECT = Project(id=uuid.uuid4(), slug="comp", name="Comp")
SOFIA, LENA = person("sofia"), person("lena", "Finance")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _decided(store: Store, key: str, n: int) -> None:
    await store.add_decision(
        NO_SESSION,
        ORG,
        NewDecision(
            key=key,
            scope={},
            value="Keep it as it is",
            department_id=DEPTS["Finance"].id,
            decided_by=None,
            rules=None,
            cr_id="CR-0990",
        ),
        decision_id=f"D-09{n}",
    )


async def test_intent_is_never_reused_and_the_premise_key_stays_the_explorers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = Store(ORG, [SOFIA, LENA])
    store.install(monkeypatch)
    for n, key in enumerate(
        (PREMISE_KEY, INTENT_KEY, "crm.deal.amendments", "comp.policy.by")
    ):
        await _decided(store, key, n)
    reply = json.loads(JSON)
    asked = reply["ambiguities"]
    asked[1]["decides"] = "intent"  # crm.deal.amendments, the requester's
    asked.append(asked[0] | {"key": PREMISE_KEY, "decides": "intent"})
    cr, _ = await intake.submit(
        NO_SESSION,
        ORG,
        PROJECT,
        SOFIA,
        TEXT,
        "k-1",
        auto_route_departments=dept_ids(NAMES),
    )
    with scripted(monkeypatch, [json.dumps(reply)]):
        await understand(cr_id=cr.id)
    status = {q.key: q.status for q in store.questions.values()}
    assert PREMISE_KEY not in status  # left free for the Explorer's premise check
    assert status[INTENT_KEY] == "asked"  # never another CR's answer
    assert status["crm.deal.amendments"] == "asked"
    assert status["comp.policy.by"] == "reused"  # a rule still is
