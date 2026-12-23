"""``-m live`` only: the real ``embed`` alias, so it needs the variables that
``config/models.yaml`` names for it. Two different texts give two different vectors of
the column's width, one call each."""

import pytest

from core import llm
from core.db.models import EMBEDDING_DIMENSIONS

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_two_texts_give_two_vectors_one_call_each() -> None:
    with llm.metered() as meter:
        a, b = await llm.embed(["commission rate", "net book value"])
    await llm.flush()
    assert len(a) == len(b) == EMBEDDING_DIMENSIONS
    assert a != b
    assert meter.calls == 2
