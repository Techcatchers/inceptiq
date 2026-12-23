import re
from collections.abc import Callable
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import NoReturn, cast

import pytest

from core.integrations import PluginLoadError, Registry
from core.integrations.conftest import Recorder
from inceptiq_sdk import (
    Batch,
    Connection,
    FixtureMissing,
    Mode,
    Query,
)
from inceptiq_sdk import RateLimited as RateLimitedError
from inceptiq_sdk.testkit import block_network

ENV = {"IQ_PLUGIN_TOY_API_KEY": "k-123"}
"""The toy's deployment settings: every enabled plugin runs live (ADR 0003 §1)."""
type EditToy = Callable[[str, str, str], None]


def test_nothing_enabled_still_lists_every_manifest(
    toy_entry_point: EntryPoint,
) -> None:
    registry = Registry.load([], {})
    assert "toy" in [manifest.id for manifest in registry.manifests()]
    assert registry.verbs() == []
    assert registry.modes() == {}


def test_env_settings_route_by_field_name(toy_entry_point: EntryPoint) -> None:
    environ = {
        "IQ_PLUGIN_TOY_REGION": "us",  # config: credentials would reject it
        "IQ_PLUGIN_TOY_API_KEY": "k-123",  # credentials: config would reject it
        "IQ_PLUGIN_OTHER_MODE": "nonsense",  # another plugin's, so not read
    }
    assert Registry.load(["toy"], environ).modes() == {"toy": Mode.LIVE}


@pytest.mark.parametrize(
    ("enabled", "environ", "error"),
    [
        (["nope"], {}, "plugin 'nope' can't load: it is enabled but not installed"),
        (["toy"], {}, "set IQ_PLUGIN_TOY_API_KEY in the environment (.env)"),
        *[
            (
                ["toy"],
                ENV | {"IQ_PLUGIN_TOY_MODE": mode},
                "IQ_PLUGIN_TOY_MODE is retired: remove this line",
            )
            for mode in ("live", "recorded", "")
        ],
        (
            ["toy"],
            ENV | {"IQ_PLUGIN_TOY_COLOUR": "teal"},
            "plugin 'toy' can't load: IQ_PLUGIN_TOY_COLOUR isn't one of its settings",
        ),
        (
            ["toy"],
            {"IQ_PLUGIN_TOY_API_KEY": ""},
            "plugin 'toy' can't load: set IQ_PLUGIN_TOY_API_KEY in",
        ),
        (["toy", "toy"], ENV, "plugin 'toy' can't load: it is enabled twice"),
    ],
)
def test_bad_settings_fail_boot_naming_the_plugin(
    toy_entry_point: EntryPoint, enabled: list[str], environ: dict[str, str], error: str
) -> None:
    with pytest.raises(PluginLoadError, match=re.escape(error)):
        Registry.load(enabled, environ)


@pytest.mark.parametrize(
    ("name", "old", "new", "error"),
    [
        ("inceptiq-plugin.toml", '"crm"', '"sheet"', "import failed: iq_toy: invalid"),
        ("inceptiq-plugin.toml", ', "probe"]', "]", "probe isn't declared"),
        ("__init__.py", "plugin = ToyPlugin()", "1 / 0", "import failed: division"),
        (
            "__init__.py",
            "plugin = ToyPlugin()",
            "plugin = 1",
            "isn't a Plugin instance",
        ),
    ],
)
def test_a_broken_plugin_fails_boot_even_when_disabled(
    edit_toy: EditToy, name: str, old: str, new: str, error: str
) -> None:
    edit_toy(name, old, new)
    with pytest.raises(PluginLoadError, match=f"^plugin 'toy' can't load: .*{error}"):
        Registry.load([], {})


def test_two_distributions_with_one_id_fail_boot(
    toy_entry_point: EntryPoint, tmp_path: Path
) -> None:
    twin = tmp_path / "iq_toy_twin-0.1.0.dist-info"
    twin.mkdir()
    (twin / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: iq-toy-twin\nVersion: 0.1.0\n"
    )
    (twin / "entry_points.txt").write_text(
        "[inceptiq.integrations]\ntoy = iq_toy:plugin\n"
    )
    with pytest.raises(PluginLoadError, match="two distributions install it"):
        Registry.load([], {})


@pytest.mark.anyio
async def test_verbs_are_the_declared_ones_and_log_each_call(
    toy_entry_point: EntryPoint, logged: Recorder
) -> None:
    registry = Registry.load(["toy"], ENV)
    specs = {spec.name: spec for spec in registry.verbs()}
    assert list(specs) == ["toy.export_config", "toy.export_transactions", "toy.probe"]
    probe = specs["toy.probe"]
    assert probe.description == "Replay the recorded payout for a toy deal amount."
    assert probe.output_model.__name__ == "ProbeResult"
    export = specs["toy.export_config"]
    batch = await export.call(export.input_model.model_validate({"accounts": ["AC-1"]}))
    assert isinstance(batch, Batch)
    assert [node.ref for node in batch.nodes] == ["AC-1"]
    level, event, fields = logged.lines[-1]
    assert (level, event, fields["tool"], fields["outcome"]) == (
        "info",
        "plugin.call",
        "toy.export_config",
        "ok",
    )
    await registry.aclose()


@pytest.mark.anyio
async def test_failures_are_logged_by_kind_and_raised(
    toy_entry_point: EntryPoint, logged: Recorder
) -> None:
    registry = Registry.load(["toy"], ENV)
    probe = next(spec for spec in registry.verbs() if spec.verb == "probe")
    with pytest.raises(FixtureMissing):
        await probe.call(probe.input_model.model_validate({"amount_cents": 1}))
    level, event, fields = logged.lines[-1]
    error = cast("dict[str, str]", fields["error"])
    assert (level, event, set(error), error["kind"]) == (
        "error",
        "plugin.call",
        {"kind", "stack"},
        "FixtureMissing",
    )
    assert "in probe" in error["stack"]  # the frames, but never the message
    assert "amount_cents" not in error["stack"]
    await registry.aclose()


@pytest.mark.anyio
async def test_a_rate_limit_is_logged_as_a_warning(
    toy_entry_point: EntryPoint, logged: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def probe(self: Connection, input: object) -> NoReturn:
        """Too fast."""
        raise RateLimitedError(retry_after=10)

    registry = Registry.load(["toy"], ENV)
    spec = next(spec for spec in registry.verbs() if spec.verb == "probe")
    connection = await registry.connection("toy")
    monkeypatch.setattr(type(connection), "probe", probe)
    with pytest.raises(RateLimitedError):
        await spec.call(spec.input_model.model_validate({"amount_cents": 1}))
    level, event, fields = logged.lines[-1]
    assert (level, event, fields["attrs"]) == (
        "warning",
        "plugin.rate_limited",
        {"retry_after_s": 10},
    )
    await registry.aclose()


def test_a_plugin_without_live_mode_fails_boot(edit_toy: EditToy) -> None:
    edit_toy(
        "__init__.py", "modes = frozenset(Mode)", "modes = frozenset({Mode.RECORDED})"
    )
    with pytest.raises(
        PluginLoadError,
        match=re.escape("toy config: mode: live isn't offered (recorded)"),
    ):
        Registry.load(["toy"], ENV)


def test_each_env_key_belongs_to_the_longest_matching_id(
    toy_copy: Callable[[str], None],
) -> None:
    """``erp`` and ``crm_cua`` can both be installed (ADR 0003 §1)."""
    toy_copy("toy_extra")
    both = {"IQ_PLUGIN_TOY_API_KEY": "k-1", "IQ_PLUGIN_TOY_EXTRA_API_KEY": "k-2"}
    registry = Registry.load(["toy", "toy_extra"], both)
    assert registry.secret_digest("toy") != registry.secret_digest("toy_extra")
    alone = Registry.load(["toy"], {"IQ_PLUGIN_TOY_API_KEY": "k-1"})
    assert registry.secret_digest("toy") == alone.secret_digest("toy")
    with pytest.raises(PluginLoadError, match="set IQ_PLUGIN_TOY_API_KEY in"):
        Registry.load(["toy"], {"IQ_PLUGIN_TOY_EXTRA_API_KEY": "k-2"})


def test_boot_opens_no_socket(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    block_network(monkeypatch)
    assert Registry.load(["toy"], ENV).modes() == {"toy": Mode.LIVE}


@pytest.mark.anyio
async def test_a_verb_refuses_another_verbs_input(toy_entry_point: EntryPoint) -> None:
    registry = Registry.load(["toy"], ENV)
    export = next(spec for spec in registry.verbs() if spec.verb == "export_config")
    with pytest.raises(TypeError, match=r"toy.export_config takes ToyScope, not Query"):
        await export.call(Query())


@pytest.mark.anyio
async def test_closing_closes_every_connection_and_reports_each_failure(
    toy_copy: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing_close(self: Connection) -> NoReturn:
        msg = "close failed"
        raise RuntimeError(msg)

    async def recording_close(self: Connection) -> None:
        closed.append(self)

    closed: list[Connection] = []
    toy_copy("toy2")
    registry = Registry.load(["toy", "toy2"], ENV | {"IQ_PLUGIN_TOY2_API_KEY": "k-2"})
    first, second = [await registry.connection(pid) for pid in ("toy", "toy2")]
    monkeypatch.setattr(type(first), "aclose", failing_close)
    monkeypatch.setattr(type(second), "aclose", recording_close)
    with pytest.raises(ExceptionGroup) as caught:
        await registry.aclose()
    assert closed == [second]
    (failure,) = caught.value.exceptions
    assert failure.__notes__ == ["closing plugin 'toy'"]
    await registry.aclose()  # nothing left open, so nothing to report


@pytest.mark.anyio
async def test_connections_are_reused_until_closed(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[Connection] = []

    async def aclose(self: Connection) -> None:
        closed.append(self)

    registry = Registry.load(["toy"], ENV)
    first = await registry.connection("toy")
    monkeypatch.setattr(type(first), "aclose", aclose)
    assert await registry.connection("toy") is first
    await registry.aclose()
    assert closed == [first]
    assert await registry.connection("toy") is not first
    with pytest.raises(LookupError, match="isn't enabled"):
        await registry.connection("nope")


@pytest.mark.anyio
async def test_a_planning_plugins_export_is_never_an_agent_tool(
    edit_toy: EditToy,
) -> None:
    """ADR 0006 §8: only the sync exports a planning model, one ref of the saved scope
    at a time; the registry neither lists nor runs it as a tool."""
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "planning"')
    registry = Registry.load(["toy"], ENV)
    assert [spec.name for spec in registry.verbs()] == [
        "toy.export_transactions",
        "toy.probe",
    ]
    with pytest.raises(ValueError, match="the sync's alone"):
        await registry.call("toy", "export_config", Query())
    await registry.aclose()


@pytest.mark.anyio
async def test_a_tickets_plugins_export_is_never_an_agent_tool(
    edit_toy: EditToy,
) -> None:
    """ADR 0011 §2: only the ticket sync reads a project's issues, one ref of the saved
    scope at a time; a pasted key is the plugin's pure ``ticket_key``."""
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "tickets"')
    registry = Registry.load(["toy"], ENV)
    assert [spec.name for spec in registry.verbs()] == [
        "toy.export_config",
        "toy.probe",
    ]
    with pytest.raises(ValueError, match="the sync's alone"):
        await registry.call("toy", "export_transactions", Query())
    assert registry.ticket_key("toy", "REQ-1") is None  # the SDK's default
    assert registry.ticket_key("nobody", "REQ-1") is None
    await registry.aclose()
