"""Model facade (PRD 06 §2, 14 §3): the only module that imports litellm.

Callers name an alias from ``config/models.yaml`` (``fast``, ``workhorse`` and so on);
provider model IDs live only there and in its variants, which ``IQ_MODELS`` picks between
(``MODELS_YAML``). One in-process LiteLLM Router serves every alias.

Every completion and embedding is metered: inside ``metered()``, its tokens and cost add
up on the caller's ``Meter``, with the Router's tries and the replies refused (an agent
run's ``agent_run`` row reads it, ``Meter.spent``).

Note: routing and metering only. Token caps and budgets land with the second agent.
"""

import asyncio
import os
from collections.abc import Awaitable, Generator, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, TypedDict, cast

import yaml
from litellm.exceptions import AuthenticationError
from litellm.litellm_core_utils.logging_worker import (  # pyright: ignore[reportMissingTypeStubs]
    GLOBAL_LOGGING_WORKER,
)
from litellm.router import Router

from core.llm.tries import DeadlineError, counting, watch

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
_ENV_REF = "os.environ/"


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


def _tried(tries: int) -> None:
    for meter in _meters.get():
        meter.tries = max(meter.tries, tries)


def _record(response: Any) -> None:  # Any: LiteLLM's ModelResponse
    usage: object = getattr(response, "usage", None)
    hidden = cast("dict[str, object]", getattr(response, "_hidden_params", None) or {})
    cost = hidden.get("response_cost")
    tokens_in = int(cast("int", getattr(usage, "prompt_tokens", 0) or 0))
    tokens_out = int(cast("int", getattr(usage, "completion_tokens", 0) or 0))
    for meter in _meters.get():
        meter.calls += 1
        meter.tokens_in += tokens_in
        meter.tokens_out += tokens_out
        if isinstance(cost, (int, float)):
            meter.cost_microusd += round(cost * 1_000_000)


class ModelConfigError(Exception):
    """``config/models.yaml`` can't serve the request as configured. Never papered over."""


def models_file(name: str) -> Path:
    """The alias file ``IQ_MODELS=<name>`` picks: ``config/models.yaml`` when empty, else
    ``config/models.<name>.yaml``.

    Raises:
        ModelConfigError: There is no such file, so a typo stops the app at start rather
            than running on the default's providers.
    """
    if not name:
        return CONFIG_DIR / "models.yaml"
    names = sorted(
        path.name.removeprefix("models.").removesuffix(".yaml")
        for path in CONFIG_DIR.glob("models.*.yaml")
    )
    if name not in names:
        msg = f"IQ_MODELS={name!r} has no config/models.{name}.yaml; there are {names}"
        raise ModelConfigError(msg)
    return CONFIG_DIR / f"models.{name}.yaml"


MODELS_YAML = models_file(os.environ.get("IQ_MODELS", "").strip())
"""The alias file in use, read once at import."""


class EmbedError(Exception):
    """An ``embed()`` call failed: the provider, the config, or an answer of the wrong
    shape. The cause is chained; the message holds no input text."""


MODEL_AUTH = "model_auth"
"""A failed call's kind when the provider refused our credentials: expired (a person's
``gcloud`` login needs renewing), missing or revoked. Not the model's fault."""
_AUTH_SIGNS = (
    "reauthentication is needed",
    "invalid_grant",
    "could not automatically determine credentials",
)


def failure_kind(error: BaseException) -> str:
    """A failed model call's kind for the ledger and the UI: ``MODEL_AUTH`` when the
    credentials were refused, else the exception's class name. LiteLLM rewraps the
    credentials error as a server or connection error, so its text is read too; the
    text is never returned (it may quote a prompt)."""
    seen: BaseException | None = error
    for _ in range(10):  # a cause chain may loop
        if seen is None:
            break
        text = str(seen).casefold()
        if isinstance(seen, AuthenticationError) or any(s in text for s in _AUTH_SIGNS):
            return MODEL_AUTH
        seen = seen.__cause__ or seen.__context__
    return type(error).__name__


EFFORTS = frozenset({"low", "medium", "high", "xhigh", "max"})
"""The values an alias's ``output_config.effort`` takes."""


def _refs(value: object) -> Iterator[str]:
    """Every ``os.environ/`` name in ``value``, at any depth: a nested setting, such as an
    effort in ``output_config``, comes from ``.env`` like a top-level one."""
    if isinstance(value, str) and value.startswith(_ENV_REF):
        yield value.removeprefix(_ENV_REF)
    elif isinstance(value, dict):
        for item in cast("dict[str, object]", value).values():
            yield from _refs(item)
    elif isinstance(value, list):
        for item in cast("list[object]", value):
            yield from _refs(item)


def _resolved(value: object) -> object:
    """``value`` with every ``os.environ/`` reference read from the environment, at any
    depth (LiteLLM itself reads only top-level ones)."""
    if isinstance(value, str) and value.startswith(_ENV_REF):
        return os.environ[value.removeprefix(_ENV_REF)]
    if isinstance(value, dict):
        return {k: _resolved(v) for k, v in cast("dict[str, object]", value).items()}
    if isinstance(value, list):
        return [_resolved(v) for v in cast("list[object]", value)]
    return value


def _missing_env(model_list: list[dict[str, Any]]) -> list[str]:
    refs = {name for model in model_list for name in _refs(model["litellm_params"])}
    return sorted(name for name in refs if not os.environ.get(name))


def _with_nested_env(params: dict[str, Any]) -> dict[str, Any]:
    """``params`` with its references read, and an effort checked: a bad value stops
    the router being built rather than failing a request with a 400."""
    out = cast("dict[str, Any]", _resolved(params))
    # ``output_config`` itself, not ``extra_body``: the provider adapter sends an
    # ``extra_body`` key as it is, which the API refuses.
    effort = cast("dict[str, Any]", out.get("output_config") or {}).get("effort")
    if effort is not None and effort not in EFFORTS:
        raw = cast("dict[str, Any]", params.get("output_config") or {}).get("effort")
        source = (
            f" (from {raw.removeprefix(_ENV_REF)})"
            if isinstance(raw, str) and raw.startswith(_ENV_REF)
            else ""
        )
        msg = f"effort {effort!r}{source} for {params.get('model')!r} isn't one of {sorted(EFFORTS)}"
        raise ModelConfigError(msg)
    return out


def _config() -> dict[str, Any]:  # Any: YAML is untyped until LiteLLM validates it
    return cast(
        "dict[str, Any]", yaml.safe_load(MODELS_YAML.read_text(encoding="utf-8"))
    )


def worst_case_s(alias: str) -> int:
    """The longest one completion on ``alias`` can take: its timeout (the alias's own,
    else the router's) times every try (``num_retries`` + 1), from ``config/models.yaml``.

    Raises:
        ModelConfigError: no such alias, or no timeout for it.
    """
    config = _config()
    settings = cast("dict[str, Any]", config.get("router_settings") or {})
    for model in cast("list[dict[str, Any]]", config["model_list"]):
        if model["model_name"] == alias:
            params = cast("dict[str, Any]", model["litellm_params"])
            timeout = params.get("timeout", settings.get("timeout"))
            if not isinstance(timeout, int | float):
                break
            tries = int(settings.get("num_retries", 0)) + 1
            return int(timeout) * tries
    raise ModelConfigError(f"{MODELS_YAML.name} has no timeout for {alias!r}")


def env_refs() -> list[str]:
    """Every environment variable ``config/models.yaml`` references, by name."""
    model_list = cast("list[dict[str, Any]]", _config()["model_list"])
    return sorted(
        {name for model in model_list for name in _refs(model["litellm_params"])}
    )


def stand_in_env() -> dict[str, str]:
    """A test-safe value for every variable ``config/models.yaml`` references: an effort
    gets a real effort level, the rest a dummy that calls nothing.

    Note: an effort is recognised by its name ending in ``_EFFORT``; key this on the
    YAML path instead if a second kind of checked setting appears."""
    return {
        name: "high" if name.endswith("_EFFORT") else "test-only" for name in env_refs()
    }


def _native(config: dict[str, Any]) -> frozenset[str]:
    """``native_schema``'s aliases, each one in ``model_list``."""
    listed = frozenset(cast("list[str]", config.get("native_schema") or []))
    known = {
        m["model_name"] for m in cast("list[dict[str, Any]]", config["model_list"])
    }
    if unknown := sorted(listed - known):
        msg = f"{MODELS_YAML.name}'s native_schema names unknown aliases: {unknown}"
        raise ModelConfigError(msg)
    return listed


def native_schema(alias: str) -> bool:
    """Whether a call on ``alias`` sends its reply's JSON schema as ``response_format``,
    for the provider to hold the reply to it: only for an alias ``config/models.yaml``
    lists under ``native_schema``. Off for every other, since an adapter may emulate it
    with a forced tool call its model refuses.

    Raises:
        ModelConfigError: ``native_schema`` names an alias ``model_list`` doesn't hold.
    """
    return alias in _native(_config())


def _min_reply(config: dict[str, Any]) -> dict[str, int]:
    """``min_reply_tokens``, each key one of ``model_list``'s aliases."""
    listed = cast("dict[str, int]", config.get("min_reply_tokens") or {})
    known = {
        m["model_name"] for m in cast("list[dict[str, Any]]", config["model_list"])
    }
    if unknown := sorted(set(listed) - known):
        msg = f"{MODELS_YAML.name}'s min_reply_tokens names unknown aliases: {unknown}"
        raise ModelConfigError(msg)
    return listed


def reply_cap(alias: str, cap: int) -> int:
    """An agent's reply cap on ``alias``: ``cap``, or the models file's
    ``min_reply_tokens`` when that is more. A model that counts its thinking in the cap
    needs the room, or it thinks to the end and answers nothing.

    Raises:
        ModelConfigError: ``min_reply_tokens`` names an alias ``model_list`` doesn't hold.
    """
    return max(cap, _min_reply(_config()).get(alias, 0))


@cache
def router() -> Router:
    """The Router for every alias, built once. An unset ``os.environ/`` reference fails here,
    so a missing key or project never falls through to a provider's default, and so
    does a ``native_schema`` alias that isn't one."""
    # Any: YAML is untyped until LiteLLM validates the model list.
    config = cast(
        "dict[str, Any]", yaml.safe_load(MODELS_YAML.read_text(encoding="utf-8"))
    )
    model_list = cast("list[dict[str, Any]]", config["model_list"])
    _native(config)
    _min_reply(config)
    if missing := _missing_env(model_list):
        names = ", ".join(missing)
        raise ModelConfigError(
            f"{MODELS_YAML.name} needs these environment variables: {names}"
        )
    model_list = [
        {**model, "litellm_params": _with_nested_env(model["litellm_params"])}
        for model in model_list
    ]
    return Router(model_list=model_list, **config.get("router_settings", {}))


watch(failure_kind)  # a ``model.call_failed`` line per failed try


def aliases() -> list[str]:
    """Every alias the Router in use serves (``config/models.yaml``'s, or a test's own
    Router's): its registry's names, ``get_model_names`` before LiteLLM 1.109."""
    return router().registry().names()


DEADLINE_SLACK_S = 60
"""What a call may take beyond its tries' timeouts: LiteLLM's sleeps between tries
(capped at its ``MAX_RETRY_DELAY``, 8 s) and a cooldown."""


def deadline_s(alias: str) -> float:
    """One call's whole deadline on ``alias``: every try's timeout, then the slack, read
    from the router in use (its deployments' ``timeout``, else the router's). That
    timeout is httpx's, between two reads, never the call's: a reply whose bytes keep
    coming (or a stall LiteLLM never times out) would wait forever without this (24 Nov:
    three calls held a PROTOLAB eval for over an hour)."""
    serving = router()
    found = serving.registry().deployments(
        model_name=alias
    )  # was get_model_list (LiteLLM 1.109)
    deployments = cast("list[dict[str, Any]]", list(found or []))
    per_try = max(
        (
            float(d["litellm_params"].get("timeout") or serving.timeout)
            for d in deployments
        ),
        default=float(serving.timeout),
    )
    return per_try * (int(serving.num_retries or 0) + 1) + DEADLINE_SLACK_S


async def _bounded[T](alias: str, call: Awaitable[T]) -> T:
    """``call`` within ``deadline_s(alias)``, or ``DeadlineError`` (a ``TimeoutError``):
    the one place every model call gets a total deadline."""
    limit = deadline_s(alias)
    clock = asyncio.timeout(limit)
    try:
        async with clock:
            return await call
    except TimeoutError as error:
        if clock.expired():
            raise DeadlineError(alias, limit) from error
        raise


async def acompletion(alias: str, **kwargs: Any) -> Any:
    """One chat completion on ``alias``; ``kwargs`` are LiteLLM's (messages, tools and so on).

    Returns LiteLLM's response object unchanged (hence ``Any``): its one consumer, the ADK
    bridge in ``core.agents.runtime``, hands it straight to ADK's LiteLLM adapter.
    """
    if alias not in aliases():
        raise ModelConfigError(
            f"unknown model alias {alias!r}; aliases live in {MODELS_YAML.name}"
        )
    # LiteLLM leaves its **kwargs untyped, so the overloads are partly unknown to pyright.
    with counting(alias) as count:
        call = router().acompletion(model=alias, **kwargs)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        try:
            response = await _bounded(alias, call)  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
        except Exception as error:  # LiteLLM's hook counted each failed try
            _tried(max(count.tries + isinstance(error, DeadlineError), 1))
            raise
    _tried(count.tries + 1)
    _record(response)
    return response  # pyright: ignore[reportUnknownVariableType]


EMBED = "embed"
_EMBED_AT_ONCE = 8


def _deployments(alias: str) -> list[dict[str, Any]]:
    found = [
        m
        for m in cast("list[dict[str, Any]]", _config()["model_list"])
        if m["model_name"] == alias
    ]
    if not found:
        msg = f"unknown model alias {alias!r}; aliases live in {MODELS_YAML.name}"
        raise ModelConfigError(msg)
    return found


def check_alias(alias: str) -> None:
    """Boot's check for one alias: every ``os.environ/`` variable it references is
    set. No network.

    Raises:
        ModelConfigError: The alias is unknown, or a variable it needs is unset.
    """
    if missing := _missing_env(_deployments(alias)):
        names = ", ".join(missing)
        msg = f"the {alias!r} alias needs these environment variables: {names}"
        raise ModelConfigError(msg)


def embed_identity() -> str:
    """What the ``embed`` alias resolves to (its deployments' models), so a stored
    vector can say which model made it: a change of model re-embeds."""
    models = (str(m["litellm_params"]["model"]) for m in _deployments(EMBED))
    return ",".join(sorted(models))


@cache
def _embed_router() -> Router:
    """A Router for the ``embed`` alias alone, so embedding needs only its own
    variables (``check_alias``), not every alias's."""
    check_alias(EMBED)
    settings = cast("dict[str, Any]", _config().get("router_settings", {}))
    return Router(model_list=_deployments(EMBED), **settings)


async def _embed_one(text: str, gate: asyncio.Semaphore) -> list[float]:
    async with gate:
        with counting(EMBED):
            call = _embed_router().aembedding(model=EMBED, input=[text])  # pyright: ignore[reportUnknownMemberType]
            response = await _bounded(EMBED, call)
    _record(response)
    data = cast("list[Any]", response.data)  # pyright: ignore[reportUnknownMemberType] - LiteLLM's Embedding objects
    (item,) = data  # one text in, one vector out, or it isn't what was asked
    return [float(x) for x in cast("list[float]", item.embedding)]


async def embed(texts: Sequence[str]) -> list[list[float]]:
    """One vector per text, in order, on the ``embed`` alias; metered like a completion.

    Note: one call per text, ``_EMBED_AT_ONCE`` at a time. LiteLLM sends a list on
    this alias's provider as the parts of one content and answers with one vector for
    all of them, so a batch can't share a call.

    Raises:
        EmbedError: Any failure (an unset variable included), the cause chained.
            Nothing is retried here beyond the Router's own ``num_retries``.
    """
    gate = asyncio.Semaphore(_EMBED_AT_ONCE)
    try:  # the first failure cancels the rest
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(_embed_one(t, gate)) for t in texts]
    except ExceptionGroup as failed:
        first = failed.exceptions[0]
        msg = f"embedding failed ({type(first).__name__})"
        raise EmbedError(msg) from first
    return [task.result() for task in tasks]


async def flush() -> None:
    """Wait for LiteLLM's success and failure callbacks. Await it before the event loop
    closes (the end of a run or a test), or they're dropped."""
    # LiteLLM queues them from a task it schedules after returning; one yield lets it run.
    await asyncio.sleep(0)
    await GLOBAL_LOGGING_WORKER.flush()
