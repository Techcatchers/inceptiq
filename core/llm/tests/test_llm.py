"""The model facade, offline: LiteLLM's ``mock_response`` stands in for the provider."""

from collections.abc import Iterator
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import pytest

from core import llm
from core.db.models import EMBEDDING_DIMENSIONS
from core.llm import fake


@pytest.fixture(autouse=True)
def fresh_router(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name, value in llm.stand_in_env().items():  # what config/models.yaml references
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    llm._embed_router.cache_clear()  # pyright: ignore[reportPrivateUsage]
    yield
    llm.router.cache_clear()
    llm._embed_router.cache_clear()  # pyright: ignore[reportPrivateUsage]


def test_an_unset_env_reference_fails_at_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.ModelConfigError, match="GEMINI_API_KEY"):
        llm.router()


@pytest.mark.anyio
async def test_completes_on_an_alias_only() -> None:
    reply = await llm.acompletion(
        "fast", messages=[{"role": "user", "content": "hi"}], mock_response="ok"
    )
    await llm.flush()
    assert reply.choices[0].message.content == "ok"
    with pytest.raises(llm.ModelConfigError, match="'not-an-alias'"):
        await llm.acompletion("not-an-alias", messages=[], mock_response="ok")


def test_env_refs_are_read_from_the_config() -> None:
    assert llm.env_refs() == ["ANTHROPIC_API_KEY", "GEMINI_API_KEY"]


class _Router:
    """Stands in for the Router's ``aembedding``: one vector per call, of the text's
    length, with usage and a cost as LiteLLM reports them."""

    def __init__(
        self, *, vectors_per_call: int = 1, fail_on: str | None = None
    ) -> None:
        self.inputs: list[list[str]] = []
        self.vectors_per_call = vectors_per_call
        self.fail_on = fail_on

    async def aembedding(self, model: str, input: list[str]) -> SimpleNamespace:
        assert model == "embed"
        self.inputs.append(input)
        if input == [self.fail_on]:
            raise ConnectionError("down")
        (text,) = input
        item = SimpleNamespace(embedding=[float(len(text))])
        return SimpleNamespace(
            data=[item] * self.vectors_per_call,
            usage=SimpleNamespace(prompt_tokens=len(text), completion_tokens=0),
            _hidden_params={"response_cost": 2e-7},
        )


@pytest.mark.anyio
async def test_embed_is_one_call_per_text_in_order_and_metered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_router = _Router()
    monkeypatch.setattr(llm, "_embed_router", cache(lambda: fake_router))
    with llm.metered() as meter:
        got = await llm.embed(["a", "bbb", "cc"])
    assert got == [[1.0], [3.0], [2.0]]
    assert sorted(fake_router.inputs) == [["a"], ["bbb"], ["cc"]]
    assert (meter.calls, meter.tokens_in, meter.cost_microusd) == (3, 6, 0)  # 0.2 each
    assert await llm.embed([]) == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("router", "cause"),
    [
        (_Router(fail_on="Comm Basis"), ConnectionError),
        (_Router(vectors_per_call=2), ValueError),
    ],
)
async def test_embed_fails_loudly_with_the_cause_and_no_text(
    monkeypatch: pytest.MonkeyPatch, router: _Router, cause: type[Exception]
) -> None:
    monkeypatch.setattr(llm, "_embed_router", cache(lambda: router))
    with pytest.raises(llm.EmbedError) as raised:
        await llm.embed(["Comm %", "Comm Basis"])
    assert isinstance(raised.value.__cause__, cause)
    assert "Comm" not in str(raised.value)


def test_check_alias_needs_only_that_aliases_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")  # other aliases' key: not embed's
    llm.check_alias("embed")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.ModelConfigError, match=r"'embed'.*GEMINI_API_KEY"):
        llm.check_alias("embed")
    with pytest.raises(llm.ModelConfigError, match="'nope'"):
        llm.check_alias("nope")


def test_embed_identity_is_the_aliases_model() -> None:
    identity = llm.embed_identity()
    assert identity
    assert "os.environ" not in identity


@pytest.mark.anyio
async def test_embed_with_an_unset_variable_fails_as_an_embed_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.EmbedError) as raised:
        await llm.embed(["x"])
    assert isinstance(raised.value.__cause__, llm.ModelConfigError)


def test_the_fake_and_the_column_are_one_width() -> None:
    assert fake.DIMENSIONS == EMBEDDING_DIMENSIONS


def test_an_aliass_worst_case_is_its_timeout_times_every_try(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = tmp_path / "models.yaml"
    models.write_text(
        "model_list:\n"
        "  - model_name: own\n"
        "    litellm_params: { model: x/own, timeout: 50 }\n"
        "  - model_name: shared\n"
        "    litellm_params: { model: x/shared }\n"
        "router_settings: { num_retries: 2, timeout: 120 }\n"
    )
    monkeypatch.setattr(llm, "MODELS_YAML", models)
    assert llm.worst_case_s("own") == 150
    assert llm.worst_case_s("shared") == 360
    with pytest.raises(llm.ModelConfigError, match="no timeout for 'nope'"):
        llm.worst_case_s("nope")


def test_min_reply_tokens_for_an_unknown_alias_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = tmp_path / "models.yaml"
    models.write_text(
        "model_list:\n"
        "  - model_name: own\n"
        "    litellm_params: { model: x/own }\n"
        "min_reply_tokens: { own: 900, typo: 900 }\n"
    )
    monkeypatch.setattr(llm, "MODELS_YAML", models)
    with pytest.raises(llm.ModelConfigError, match=r"unknown aliases: \['typo'\]"):
        llm.reply_cap("own", 100)


def _models(tmp_path: Path, effort: str) -> Path:
    models = tmp_path / "models.yaml"
    models.write_text(
        "model_list:\n"
        "  - model_name: deep\n"
        "    litellm_params: { model: x/deep, output_config: "
        f"{{ effort: {effort} }} }}\n"
    )
    return models


def test_an_alias_effort_comes_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A nested ``os.environ/`` reference is listed, required and read, like a top-level
    one: an alias's effort is set in ``.env``."""
    monkeypatch.setattr(
        llm, "MODELS_YAML", _models(tmp_path, "os.environ/IQ_TEST_EFFORT")
    )
    llm.router.cache_clear()
    assert llm.env_refs() == ["IQ_TEST_EFFORT"]
    monkeypatch.delenv("IQ_TEST_EFFORT", raising=False)
    with pytest.raises(llm.ModelConfigError, match="IQ_TEST_EFFORT"):
        llm.router()
    monkeypatch.setenv("IQ_TEST_EFFORT", "xhigh")
    params = {
        "model": "x/deep",
        "output_config": {"effort": "os.environ/IQ_TEST_EFFORT"},
    }
    assert llm._with_nested_env(params)["output_config"] == {  # pyright: ignore[reportPrivateUsage]
        "effort": "xhigh"
    }
    llm.router.cache_clear()


def test_an_effort_that_isnt_one_stops_the_router() -> None:
    params = {"model": "x/deep", "output_config": {"effort": "extreme"}}
    with pytest.raises(llm.ModelConfigError, match="effort 'extreme'"):
        llm._with_nested_env(params)  # pyright: ignore[reportPrivateUsage]


def test_a_refused_login_is_named_whatever_litellm_wraps_it_in() -> None:
    expired = (
        "Reauthentication is needed. Please run `gcloud auth application-default login`"
    )
    wrapped = ValueError("Vertex_aiException InternalServerError")
    wrapped.__cause__ = RuntimeError(expired)
    assert llm.failure_kind(wrapped) == llm.MODEL_AUTH
    assert llm.failure_kind(RuntimeError(expired)) == llm.MODEL_AUTH
    assert llm.failure_kind(TimeoutError()) == "TimeoutError"


def test_native_schema_is_off_and_names_only_real_aliases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Off for every alias in the shipped config (PROTOLAB 0.6.1); an alias the list
    names that ``model_list`` doesn't hold stops boot (rule 7)."""
    assert not any(
        llm.native_schema(a) for a in ("workhorse", "crosscheck", "evaluator")
    )
    models = tmp_path / "models.yaml"
    models.write_text(
        "model_list:\n"
        "  - model_name: own\n"
        "    litellm_params: { model: x/own }\n"
        "native_schema: [own]\n"
    )
    monkeypatch.setattr(llm, "MODELS_YAML", models)
    assert llm.native_schema("own")
    assert not llm.native_schema("other")
    models.write_text(models.read_text().replace("[own]", "[own, nope]"))
    with pytest.raises(llm.ModelConfigError, match="unknown aliases: \\['nope'\\]"):
        llm.native_schema("own")
    with pytest.raises(llm.ModelConfigError, match="unknown aliases"):
        llm.router()
