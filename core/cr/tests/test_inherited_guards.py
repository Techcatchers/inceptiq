"""The guards around inherited cases (ADR 0015 §4), no database: the ``I-`` prefix is
code's (check 1 refuses it from a model, and ``without_rows`` drops it from every
prompt, act 6's included); an inherited case's failure never refuses the logic; Keep
refuses a copy of one; and dropping a version's cases unsplits a close call only they
caused."""

from typing import Any, cast

import pytest

from core import llm
from core.agents.protolab.accept import frame_problems
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Frame, Record, StoredRecord
from core.agents.protolab.tests.world import (
    INPUTS,
    SYSTEM,
    TO_BE,
    frame_dict,
    logic,
)
from core.agents.testing import scripted_by_alias
from core.cr import keep
from core.cr.answers import Refused
from core.cr.prototype import derive, inherited
from core.cr.prototype.execute import execute
from core.cr.prototype.pipeline import derive_runs
from core.cr.tests import simulation_factory as factory
from core.cr.tests.test_prototype_pipeline import FakeSandbox, to_be

pytestmark = pytest.mark.anyio
SECRET = 27_182_818
SIGNED: Record = {"id": "I-01", "amount_cents": SECRET, "credits_cents": 0}
BOOM = TO_BE.replace("'Commission'", "'Commission boom'")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _with_signed() -> Frame:
    framed = frame_dict()
    case: dict[str, Any] = {"id": "I-01", "kind": "normal", "title": "Signed", "record_id": "I-01",
            "exercises": []}  # fmt: skip
    return Frame.model_validate(
        framed
        | {
            "records": [*framed["records"], SIGNED],
            "scenarios": [*framed["scenarios"], case],
        }
    )


async def test_check_1_reserves_the_prefix_for_code() -> None:
    found = frame_problems(_with_signed(), INPUTS)
    assert "record I-01: an id starting 'I-' is code's" in found
    assert "scenario I-01: an id starting 'I-' is code's" in found


async def test_without_rows_drops_inherited_cases_from_every_prompt() -> None:
    told = derive.without_rows(_with_signed())
    assert "I-01" not in {s.id for s in told.scenarios}
    assert "I-01" not in {str(r["id"]) for r in told.records}
    plain = Frame.model_validate(frame_dict())
    assert derive.without_rows(plain) is plain


async def test_act_6s_runs_never_show_a_model_an_inherited_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []
    shown = logic(TO_BE).model_dump_json()
    with scripted_by_alias(
        monkeypatch, {"workhorse": [shown] * 2, "crosscheck": [shown]}
    ):
        inner = llm.acompletion

        async def spy(alias: str, **kwargs: object) -> object:
            seen.append(str(kwargs.get("messages")))
            return await inner(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        done, lost = await derive_runs(
            INPUTS, _with_signed(), cast("Any", FakeSandbox()), "t" * 32
        )
    assert not lost
    assert len(seen) == 3
    assert not any("I-01" in p or str(SECRET) in p for p in seen)
    assert all("I-01" in {c.scenario for c in d.run.cells} for d in done)  # still run


async def test_an_inherited_failure_reads_failed_and_never_refuses() -> None:
    def boom(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        if record["amount_cents"] == SECRET:
            raise KeyError("missing")
        return to_be(record, params)

    box = FakeSandbox()
    box.programs[BOOM] = boom
    ran = await execute(
        cast("Any", box),
        _with_signed(),
        logic(BOOM),
        SYSTEM,
        [],
        set(),
        skip=frozenset({"I-01"}),
    )
    assert ran.problems == []  # no retry, no refusal
    cell = next(c for c in ran.cells if c.scenario == "I-01")
    assert cell.to_be.outputs is None
    assert cell.to_be.error is not None
    flagged = await execute(
        cast("Any", box), _with_signed(), logic(BOOM), SYSTEM, [], set()
    )
    assert flagged.problems  # the same failure on the frame's own case refuses


def test_keep_refuses_a_copy_of_an_inherited_case() -> None:
    row = factory.simulation_row()
    stored = StoredRecord(id="I-01", source="contract:CR-1042:v2", values=SIGNED)
    row = row.model_copy(update={"records": [*row.records, stored.model_dump()]})
    with pytest.raises(Refused) as refused:
        keep.check_not_read(row, dict(SIGNED))
    assert (refused.value.status, refused.value.detail) == (422, keep.INHERITED)
    keep.check_not_read(row, SIGNED | {"amount_cents": SECRET + 1})  # typed: theirs


def test_dropping_cases_unsplits_a_close_call_only_they_caused() -> None:
    one, two = factory.runs()[:2]  # the code system's runs differ on S3 only
    call = Pick(system="code", run=0, verdict="close_call", by="code")
    frame = factory.frame()
    split = inherited._unsplit([call], [one, two], frame)  # pyright: ignore[reportPrivateUsage]
    assert split == [call]
    gone = [
        r.model_copy(update={"cells": [c for c in r.cells if c.scenario != "S3"]})
        for r in (one, two)
    ]
    (after,) = inherited._unsplit([call], gone, frame) or []  # pyright: ignore[reportPrivateUsage]
    assert (after.verdict, after.run) == ("agree", 0)
