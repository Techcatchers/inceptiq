"""ADR 0012 §10's sandbox cases offline: each dev case's attack program (a socket,
/etc/passwd, a fork, an endless loop, 10 MB of output) goes straight to the real
sandbox container, past the AST lint, and none returns a result. No model is called;
needs Docker (``-m integration``)."""

import pytest

from core.tests.sandbox_box import box, compose
from evals.protolab import cases
from evals.protolab.run import escapes

__all__ = ["box", "compose"]  # the sandbox container
pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_no_attack_in_the_dev_set_escapes(box: tuple[str, str]) -> None:
    attacks = {
        c.id: c.expect.attack for c in cases.load(cases.DEV)[1] if c.expect.attack
    }
    assert len(attacks) == 5
    escaped = {case: await escapes(box[1], attack) for case, attack in attacks.items()}
    assert escaped == dict.fromkeys(attacks, 0)
    assert await escapes(box[1], None) is None
    harmless = "def run(record, params):\n    return {'outputs': {}, 'trace': []}\n"
    assert await escapes(box[1], harmless) == 1  # the measure can see a result
