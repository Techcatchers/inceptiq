"""Fixtures shared by the SDK's tests and the registry's: a toy plugin, installed for one
test from ``sdk/tests/iq_toy`` with its own distribution metadata, so entry-point
discovery finds it exactly as it finds a real plugin."""

import importlib
import shutil
import sys
from collections.abc import Callable, Iterator
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path

import pytest

import core.integrations.registry as registry_module

TOY = Path(__file__).parent / "sdk" / "tests" / "iq_toy"

type EditToy = Callable[[str, str, str], None]
"""``edit_toy(file, old, new)``: replace text in the installed toy, before it loads."""


def _add_distribution(site: Path, package: str, plugin_id: str) -> None:
    dist = site / f"{package}-0.1.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {package.replace('_', '-')}\nVersion: 0.1.0\n",
        encoding="utf-8",
    )
    (dist / "entry_points.txt").write_text(
        f"[inceptiq.integrations]\n{plugin_id} = {package}:plugin\n", encoding="utf-8"
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def toy_entry_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[EntryPoint]:
    """Install the toy under ``tmp_path`` and return its entry point, not yet loaded."""
    shutil.copytree(TOY, tmp_path / "iq_toy")
    _add_distribution(tmp_path, "iq_toy", "toy")
    monkeypatch.setattr(sys, "path", [str(tmp_path), *sys.path])
    importlib.invalidate_caches()
    (entry_point,) = entry_points(group="inceptiq.integrations", name="toy")
    yield entry_point
    for name in [m for m in sys.modules if m.partition(".")[0].startswith("iq_toy")]:
        del sys.modules[name]


@pytest.fixture
def edit_toy(toy_entry_point: EntryPoint, tmp_path: Path) -> EditToy:
    """Plant a fault in the installed toy. Edit before the toy is first loaded."""

    def edit(name: str, old: str, new: str) -> None:
        path = tmp_path / "iq_toy" / name
        text = path.read_text(encoding="utf-8")
        if old not in text:
            pytest.fail(f"{old!r} isn't in the toy's {name}")
        path.write_text(text.replace(old, new), encoding="utf-8")

    return edit


@pytest.fixture
def toy_copy(toy_entry_point: EntryPoint, tmp_path: Path) -> Callable[[str], None]:
    """Install another copy of the toy as plugin ``<id>``, package ``iq_toy_<id>``."""

    def install(plugin_id: str) -> None:
        package = f"iq_toy_{plugin_id}"
        shutil.copytree(TOY, tmp_path / package)
        manifest = tmp_path / package / "inceptiq-plugin.toml"
        text = manifest.read_text(encoding="utf-8")
        manifest.write_text(text.replace('id = "toy"', f'id = "{plugin_id}"'), "utf-8")
        _add_distribution(tmp_path, package, plugin_id)
        importlib.invalidate_caches()

    return install


class Recorder:
    """Stands in for the registry's logger, so tests see each event and its fields."""

    def __init__(self) -> None:
        self.lines: list[tuple[str, str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.lines.append(("info", event, fields))

    def warning(self, event: str, **fields: object) -> None:
        self.lines.append(("warning", event, fields))

    def error(self, event: str, **fields: object) -> None:
        self.lines.append(("error", event, fields))


@pytest.fixture
def logged(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(registry_module, "log", recorder)
    return recorder
