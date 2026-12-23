"""The sandbox's stdout cap is per request (256 KB), so a sweep of small results can
overflow it together (CR-1061, SIM-0031): the facade halves a flooded batch and sends
it again, and only a single call that floods alone keeps ``output_too_large``."""

import pytest

from core import http
from core.sandbox import Sandbox
from core.tests.test_sandbox import CALL, DISCOUNT, OUTPUTS

pytestmark = pytest.mark.anyio
FIT = 2
"""The service's stand-in cap: a batch of more calls than this floods."""
GOOD = {"outputs": {"discount": "1", "eligible": True}, "trace": ["t"]}
FLOOD = {"error": "output_too_large"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _service(sizes: list[int], *, alone_floods: bool = False):
    async def send(method: str, url: str, **kw: object) -> http.HttpResult:
        del method, url
        body = kw["json_body"]
        assert isinstance(body, dict)
        n = len(body["calls"])  # pyright: ignore[reportUnknownArgumentType]
        sizes.append(n)
        flood = n > FIT or alone_floods
        return http.HttpResult(200, {"results": [FLOOD if flood else GOOD] * n})

    return send


async def test_a_flooded_batch_is_halved_until_it_fits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sizes: list[int] = []
    monkeypatch.setattr(http, "send", _service(sizes))
    run = await Sandbox("http://sandbox:8080/").run(
        DISCOUNT, "run", [CALL] * 7, OUTPUTS
    )
    assert [r.error for r in run.results] == [None] * 7
    assert sizes == [7, 3, 1, 2, 4, 2, 2]  # halved depth first until each fits


async def test_a_call_that_floods_alone_keeps_its_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sizes: list[int] = []
    monkeypatch.setattr(http, "send", _service(sizes, alone_floods=True))
    run = await Sandbox("http://sandbox:8080/").run(
        DISCOUNT, "run", [CALL] * 3, OUTPUTS
    )
    assert [r.error for r in run.results] == ["output_too_large"] * 3
    assert sizes == [3, 1, 2, 1, 1]  # split down to single calls, never further
