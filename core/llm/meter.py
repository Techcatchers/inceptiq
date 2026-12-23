"""What model calls use: their tokens, cost and tries, added up on the caller's ``Meter``
and put on the call's span (``core.tracing``). ``core.llm`` records every call here."""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict, cast

from core import tracing


class Spent(TypedDict):
    tokens_in: int
    tokens_out: int
    cost_microusd: int
    tries: int
    refusals: int
    refused: list[str] | None


@dataclass
class Meter:
    """What the completions inside one ``metered()`` block used. Cost is in millionths of
    a dollar, an integer like all money here."""

    calls: int = 0
    model: str | None = None
    """The provider's name for the model that answered last: for a trace, never a log."""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_microusd: int = 0
    tries: int = 1
    """The most tries the Router took on any one call inside: 1 when none failed. A
    failed call counts too, so a run that ended on a provider error says how often."""
    refusals: int = 0
    """Replies refused and asked again inside (``core.agents.runtime``'s retry)."""
    problems: list[str] = field(default_factory=list[str])
    """Why each reply inside was refused, the last one's too: our checks' and the
    schema's words, which can quote the reply. Stored for admins
    (``agent_run.refused``), never logged."""

    def spent(self) -> Spent:
        """The ``agent_run`` columns this meter fills."""
        return Spent(
            tokens_in=self.tokens_in,
            tokens_out=self.tokens_out,
            cost_microusd=self.cost_microusd,
            tries=self.tries,
            refusals=self.refusals,
            refused=list(self.problems) or None,  # capped where it's stored
        )


_meters: ContextVar[tuple[Meter, ...]] = ContextVar("llm_meters", default=())


@contextmanager
def metered() -> Generator[Meter]:
    """Add up every completion made inside the block, in this task and its children.
    Blocks nest: a completion counts on every enclosing meter, so an eval's meter
    around a pipeline sees the calls each agent run meters on its own."""
    meter = Meter()
    token = _meters.set((*_meters.get(), meter))
    try:
        yield meter
    finally:
        _meters.reset(token)


def refused(problem: str, *, again: bool = True) -> None:
    """One reply refused, with why, on every enclosing meter; ``again`` when it was
    asked again (``refusals``), false for a last reply whose problems are only kept.
    Never logged: ``problem`` can quote the reply."""
    for meter in _meters.get():
        meter.refusals += again
        meter.problems.append(problem)


def tried(tries: int) -> None:
    for meter in _meters.get():
        meter.tries = max(meter.tries, tries)


def record(response: Any) -> None:  # Any: LiteLLM's ModelResponse
    usage: object = getattr(response, "usage", None)
    hidden = cast("dict[str, object]", getattr(response, "_hidden_params", None) or {})
    cost = hidden.get("response_cost")
    tokens_in = int(cast("int", getattr(usage, "prompt_tokens", 0) or 0))
    tokens_out = int(cast("int", getattr(usage, "completion_tokens", 0) or 0))
    model = getattr(response, "model", None)
    for meter in _meters.get():
        meter.calls += 1
        meter.model = str(model) if model else meter.model
        meter.tokens_in += tokens_in
        meter.tokens_out += tokens_out
        if isinstance(cost, (int, float)):
            meter.cost_microusd += round(cost * 1_000_000)


@contextmanager
def traced(
    operation: Literal["chat", "embeddings"], alias: str, given: object
) -> Generator[tracing.ModelCall]:
    """One call's span, with what it used once it's answered."""
    with tracing.model_call(operation, alias, given) as call, metered() as meter:
        yield call
        call.used(
            model=meter.model,
            tokens_in=meter.tokens_in,
            tokens_out=meter.tokens_out,
            cost_usd=meter.cost_microusd / 1_000_000,
            tries=meter.tries,
        )
