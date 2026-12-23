import tomllib
from collections.abc import Callable
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from inceptiq_sdk import Manifest, PluginContractError
from inceptiq_sdk.manifest import MANIFEST_FILE

TOY_MANIFEST = Path(__file__).parent / "iq_toy" / MANIFEST_FILE


def toy_manifest() -> dict[str, Any]:  # Any: TOML values
    return tomllib.loads(TOY_MANIFEST.read_text(encoding="utf-8"))


def test_the_toy_manifest_is_valid() -> None:
    manifest = Manifest.model_validate(toy_manifest())
    assert manifest.id == "toy"
    assert manifest.capabilities == {"export_config", "export_transactions", "probe"}
    assert manifest.scopes.required == ("accounts.read",)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", "Toy"),
        ("id", "1toy"),
        ("id", "toy-crm"),
        ("name", ""),
        ("homepage", "not a url"),
        ("category", "spreadsheet"),
        ("auth", "password"),
        ("freshness", "hourly"),
        ("data_classes", ["health"]),
        ("capabilities", []),
        ("capabilities", ["export_everything"]),
        ("capabilities", ["writeback"]),
        ("capabilities", ["writeback.Comment"]),
        ("config_schema", {"type": "array"}),
        ("config_schema", {}),
        ("scopes", {"required": ["ok"], "extra": ["no"]}),
    ],
)
def test_bad_values_are_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError, match=field):
        Manifest.model_validate(toy_manifest() | {field: value})


def test_unknown_and_missing_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        Manifest.model_validate(toy_manifest() | {"colour": "teal"})
    incomplete = toy_manifest()
    del incomplete["min_core_version"]
    with pytest.raises(ValidationError, match="min_core_version"):
        Manifest.model_validate(incomplete)


def test_writeback_kinds_and_webhooks_are_capabilities() -> None:
    caps = ["export_config", "webhooks", "writeback.comment"]
    manifest = Manifest.model_validate(toy_manifest() | {"capabilities": caps})
    assert manifest.capabilities == set(caps)


def test_the_model_is_the_published_schema() -> None:
    schema = Manifest.model_json_schema()
    assert schema["additionalProperties"] is False
    assert {"id", "capabilities", "config_schema", "min_core_version"} <= set(
        schema["required"]
    )


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ('"crm"', '"spreadsheet"', "invalid .* category"),
        ('min_core_version = "0.1.0"', "min_core_version =", "cannot read"),
    ],
)
def test_loading_a_broken_manifest_names_the_package(
    toy_entry_point: EntryPoint,
    edit_toy: Callable[[str, str, str], None],
    old: str,
    new: str,
    error: str,
) -> None:
    edit_toy(MANIFEST_FILE, old, new)
    with pytest.raises(PluginContractError, match=f"^iq_toy: {error}"):
        toy_entry_point.load()


def test_a_missing_manifest_names_the_package(
    toy_entry_point: EntryPoint, tmp_path: Path
) -> None:
    (tmp_path / "iq_toy" / MANIFEST_FILE).unlink()
    with pytest.raises(PluginContractError, match=r"^iq_toy: cannot read"):
        toy_entry_point.load()
