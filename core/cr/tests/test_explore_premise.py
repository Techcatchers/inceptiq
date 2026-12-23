"""LOGIQ's premise check (0.9.0, CR-1062) with the repositories in memory and scripted
models: the linked line items' formulas reach the Explorer as planning slices, a
``premise_conflict`` is asked of the requester once per CR (blocking, its own key in
this CR's and its wording's scope, intent, whatever the model wrote), and a re-read
never asks it again."""

import json
import uuid
from typing import Any, cast

import pytest

from core import llm, queue
from core.agents.logiq.agent import Slice
from core.agents.logiq.schemas import CodeAmbiguity
from core.agents.testing import scripted_by_alias
from core.cr import explore, explore_map, explore_plan, explore_read
from core.cr.explore_read import PREMISE_KEY
from core.cr.snapshot import PlanChoice, System
from core.cr.tests.fixture import dept_ids, person
from core.cr.tests.store import Store
from core.db import Session
from core.db.rows import PlanModelRow
from core.integrations.registry import Registry
from core.risk import routing
from core.tests.planning import A, graph

pytestmark = pytest.mark.anyio
NO_SESSION = cast("Session", None)
ORG, PROJECT = uuid.uuid4(), uuid.uuid4()
SOFIA, TOMAS = person("sofia"), person("tomas", "Finance")
BASIS = f"{A}:line_item/i3"  # Basis = Amount at Close - Credit Total
REQUEST = (
    "Net customer credits out of the commission basis, which today is paid on the"
    " full amount at close."
)
FAST, WORKHORSE = "fast", "workhorse"  # the Linker's and the Explorer's aliases


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _Registry:
    def manifests(self) -> list[object]:
        return []

    def line_url(self, *args: object) -> str | None:
        del args


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA, TOMAS])
    memory.install(monkeypatch)
    memory.plan = graph()
    explore_map.configure(cast("Registry", _Registry()))

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    async def planning_only(
        exploration_id: int, org_id: uuid.UUID, project_id: uuid.UUID
    ) -> list[System]:
        del exploration_id, org_id, project_id
        return []  # no code repo: the models are read as last synced

    monkeypatch.setattr(queue, "enqueue", enqueue)
    monkeypatch.setattr(explore_map, "wait", planning_only)
    return memory


def linker_reply() -> str:
    area = {
        "label": "Working out the commission",
        "refs": ["Comp Model / CALC Commission"],
        "why": "It pays.",
    }
    return json.dumps({"areas": [area], "terms": ["basis"]})


def premise(**changes: object) -> dict[str, object]:
    """A premise question as a model might write it: a department's key, not
    blocking, an option setting an engine rule. Code reshapes every one of those."""
    written: dict[str, object] = {
        "detector": "premise_conflict",
        "phrase": "today is paid on the full amount at close",
        "key": "comp.basis.premise",
        "scope": {},
        "question": "Already true today: Basis already subtracts DAT Sales.Credit"
        " Total from DAT Sales.Amount at Close. What should change?",
        "why": "The formula already nets credits.",
        "blocking": False,
        "decides": "rule",
        "options": [
            {"id": "keep", "text": "Keep it as it is"},
            {"id": "applied", "text": "Applied only"},
        ],
        "ref": BASIS,
        "lines": [1],
    }
    return written | changes


def explorer_reply(*ambiguities: dict[str, object]) -> str:
    note = {"ref": BASIS, "changes": "unlikely", "why": "It nets.", "lines": [1]}
    return json.dumps({"notes": [note], "ambiguities": list(ambiguities)})


def spy(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    """Each call's alias and messages, around the scripted fake already in place."""
    seen: list[tuple[str, str]] = []
    inner = llm.acompletion

    async def spying(alias: str, **kwargs: Any) -> Any:  # Any: LiteLLM's
        seen.append((alias, json.dumps(kwargs["messages"])))
        return await inner(alias, **kwargs)

    monkeypatch.setattr(llm, "acompletion", spying)
    return seen


async def new_cr(store: Store) -> str:
    cr = await store.create_cr(
        NO_SESSION,
        org_id=ORG,
        project_id=PROJECT,
        owner_id=SOFIA.id,
        title="Net credits",
        text=REQUEST,
        status="ready_to_explore",
        idempotency_key=None,
    )
    finance = dept_ids(["Finance"])
    await store.update_cr(NO_SESSION, cr.id, auto_route_departments=finance)
    return cr.id


def test_the_linked_line_items_with_a_formula_are_planning_slices() -> None:
    chosen = PlanChoice(
        chosen_by="areas",
        variant=None,
        models=[A],
        items=[BASIS, f"{A}:line_item/i4", f"{A}:line_item/gone"],
    )
    [basis] = explore_plan.line_items(graph(), chosen)  # Rate is an input: no formula
    assert (basis.ref, basis.kind, basis.commit, basis.start_line) == (
        BASIS,
        "planning",
        "v1",
        1,
    )
    assert basis.path == "Comp Model / CALC Commission / Basis"
    assert basis.lines == ("DAT Sales.Amount at Close - DAT Sales.Credit Total",)
    assert explore_plan.line_items(graph(), None) == []
    none = chosen.model_copy(update={"items": []})  # variant A: the Linker's no
    assert explore_plan.line_items(graph(), none) == []


async def test_a_premise_the_formula_contradicts_is_the_requesters_and_blocks(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)
    store.areas["request.premise"] = store.areas["finance.credits"]  # a pick: ignored
    second = premise(phrase="full amount", lines=[1])  # a second premise: one per CR
    replies = {FAST: [linker_reply()], WORKHORSE: [explorer_reply(premise(), second)]}
    with scripted_by_alias(monkeypatch, replies):
        sent = spy(monkeypatch)
        await explore.explore(cr_id=cr_id)
    [(_, linked), (_, read)] = sent
    assert "Comp Model / CALC Commission" in linked
    assert '<slice kind=\\"planning\\" ref=\\"w1/ma:line_item/i3\\"' in read
    assert "DAT Sales.Amount at Close - DAT Sales.Credit Total" in read
    [question] = [q for q in store.questions.values() if q.cr_id == cr_id]
    assert (question.key, question.scope, question.blocking) == (
        explore_read.PREMISE_KEY,
        explore_read.premise_scope(cr_id, REQUEST),
        True,
    )
    assert question.detector == "premise_conflict"
    # the requester's, though Finance is auto-routed and picked for its area
    assert (question.routed_to, question.department_id) == ([SOFIA.id], None)
    assert question.status == "asked"
    assert [o.get("rules") for o in question.options if isinstance(o, dict)] == [
        None,
        None,
    ]
    assert question.given_against == {
        "planning": {"ref": BASIS, "lines": [1], "version": "v1"}
    }
    assert store.crs[cr_id].status == "awaiting_answers"
    explored = next(e for e in store.events if e.type == "explored")
    assert explored.data["line_items_read"] == 4  # Basis, Payout, Paid, Headline
    assert explored.data["slices_read"] == 0  # no function: no code system


async def test_a_reread_never_asks_the_premise_again(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)
    replies = {FAST: [linker_reply()], WORKHORSE: [explorer_reply(premise())]}
    with scripted_by_alias(monkeypatch, replies):
        await explore.explore(cr_id=cr_id)
    await store.update_cr(NO_SESSION, cr_id, status="ready_to_explore")  # answered
    with scripted_by_alias(monkeypatch, {}):  # same versions: reused, no call
        await explore.explore(cr_id=cr_id)
    assert store.crs[cr_id].status == "in_business_review"
    moved = PlanModelRow(object=A, name="Comp Model", version="v2")
    store.plan = store.plan.model_copy(
        update={"models": [moved, *store.plan.models[1:]]}
    )
    replies = {FAST: [linker_reply()], WORKHORSE: [explorer_reply(premise())]}
    await store.update_cr(NO_SESSION, cr_id, status="ready_to_explore")
    with scripted_by_alias(monkeypatch, replies) as called:
        await explore.explore(cr_id=cr_id)
    assert called == [FAST, WORKHORSE]  # a new version is read again
    assert len([q for q in store.questions.values() if q.cr_id == cr_id]) == 1
    explored = [e for e in store.events if e.type == "explored"][-1]
    assert explored.data["questions_already_asked"] == 1


async def test_a_premise_the_source_doesnt_contradict_raises_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)
    replies = {FAST: [linker_reply()], WORKHORSE: [explorer_reply()]}
    with scripted_by_alias(monkeypatch, replies):
        await explore.explore(cr_id=cr_id)
    assert [q for q in store.questions.values() if q.cr_id == cr_id] == []
    assert store.crs[cr_id].status == "in_business_review"


def test_only_a_premise_is_reshaped_and_a_code_slice_keeps_its_commit() -> None:
    gap = CodeAmbiguity.model_validate(
        premise(detector="code_gap", ref="r", key="comp.rate")
    )
    scope = explore_read.premise_scope("CR-1", REQUEST)
    assert explore_read.premise(gap, scope) == gap
    code = Slice(ref="r", path="a.py", commit="c" * 40, start_line=1, lines=("x",))
    assert explore_read.given_against(gap, code) == {
        "code": {"ref": "r", "lines": [1], "commit": "c" * 40}
    }
    shaped = explore_read.fresh([gap, gap], frozenset(), scope)
    assert shaped == [gap]  # one per key
    assert explore_read.fresh([gap], frozenset({"comp.rate"}), scope) == []


def test_a_premise_is_scoped_to_its_wording_so_an_edit_never_reuses_its_answer() -> (
    None
):
    """``routing.reuse`` reuses a decision only where the scopes overlap: the old
    wording's premise answer never answers the new wording's (``cancel.edit``)."""
    asked = CodeAmbiguity.model_validate(premise())
    before = explore_read.premise_scope("CR-1", REQUEST)
    edited = explore_read.premise_scope("CR-1", "Edited.")
    old = explore_read.premise(asked, before)
    assert (old.key, old.scope, old.blocking, old.decides) == (
        PREMISE_KEY,
        before,
        True,
        "intent",
    )
    assert not routing.overlaps(before, edited)
    again = explore_read.premise_scope("CR-1", REQUEST)
    assert routing.overlaps(before, again)  # a re-read of the same words: once
