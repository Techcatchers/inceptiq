"""The frame's one retry on check 10 (ADR 0015 §4), the model scripted: the retry lists
check 10's problems; a retry that keeps the skeleton is taken, and one that still drops
it stands, since check 10 is waived on the last reply and never fails a simulation."""

from typing import Any

import pytest

from core import llm
from core.agents.protolab.schemas import FromContract
from core.agents.protolab.tests.test_signed_check import (
    INPUTS_SIGNED,
    NET,
    frame,
    params_with,
)
from core.agents.testing import scripted_by_alias
from core.cr.prototype import derive

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_the_retry_lists_check_10_and_the_frame_then_stands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dropped = frame(params=params_with()).model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [dropped, dropped]}) as called:
        seen: list[str] = []
        inner = llm.acompletion

        async def spy(alias: str, **kwargs: Any) -> Any:
            seen.append(str(kwargs.get("messages")))
            return await inner(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        got = await derive.frame(INPUTS_SIGNED, "t" * 32)
    assert called == ["workhorse", "workhorse"]
    assert got.output is not None
    assert got.attempts == 2  # stands: check 10 is waived
    assert "signed param credit_basis (CR-1042 v2) is missing" in seen[1]
    assert "signed param credit_basis" not in seen[0]


async def test_a_retry_that_keeps_the_skeleton_is_taken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dropped = frame(params=params_with()).model_dump_json()
    kept = frame(params=params_with(NET)).model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [dropped, kept]}):
        got = await derive.frame(INPUTS_SIGNED, "t" * 32)
    assert got.output is not None
    assert got.attempts == 2
    assert {p.name: p.source for p in got.output.params}[
        "credit_basis"
    ] == FromContract(contract="CR-1042 v2")
