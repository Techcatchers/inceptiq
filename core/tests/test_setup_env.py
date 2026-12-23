"""``scripts/setup_env.py``: the settings file a first run starts from. It runs as people
run it, in its own process, and what it writes is read back by the app's own settings."""

import json
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from core import llm
from core.api.auth.config import AuthSettings
from core.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "setup_env.py"


def run(
    file: Path, *args: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - our own script and arguments
        [sys.executable, "-I", str(SCRIPT), "--no-input", "--file", str(file), *args],
        env=env or {},
        text=True,
        capture_output=True,
        check=False,
    )


def read(file: Path) -> dict[str, str]:
    lines = file.read_text(encoding="utf-8").splitlines()
    pairs = [line.partition("=") for line in lines if not line.startswith("#")]
    return {name: value for name, _, value in pairs if name}


def test_a_first_run_writes_settings_the_app_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "settings"
    done = run(file)
    assert done.returncode == 0, done.stderr
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    values = read(file)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    assert Settings().plugins_enabled == ("database", "azure_devops")
    users = AuthSettings().ui_auth_users_json
    assert {user.role for user in users.values()} == {"admin", "editor", "viewer"}
    assert "Still to add: ANTHROPIC_API_KEY, GEMINI_API_KEY" in done.stdout


def test_every_run_has_its_own_passwords(tmp_path: Path) -> None:
    passwords: list[str] = []
    for name in ("one", "two"):
        run(tmp_path / name)
        users = json.loads(read(tmp_path / name)["UI_AUTH_USERS_JSON"])
        passwords += [user["password"] for user in users.values()]
    assert len(set(passwords)) == len(passwords)
    assert all(re.fullmatch(r"[A-Za-z0-9]{24}", password) for password in passwords)


def test_a_file_already_there_is_never_replaced(tmp_path: Path) -> None:
    file = tmp_path / "settings"
    file.write_text("MINE=1\n", encoding="utf-8")
    done = run(file)
    assert done.returncode == 1
    assert "nothing was changed" in done.stdout
    assert file.read_text(encoding="utf-8") == "MINE=1\n"


def test_a_key_from_the_environment_is_written_and_never_printed(
    tmp_path: Path,
) -> None:
    file = tmp_path / "settings"
    done = run(file, "--models", "gemini", env={"GEMINI_API_KEY": "test-key-123"})
    values = read(file)
    assert (values["IQ_MODELS"], values["GEMINI_API_KEY"]) == ("gemini", "test-key-123")
    assert "ANTHROPIC_API_KEY" not in values
    assert "test-key-123" not in done.stdout + done.stderr


def test_a_server_gets_its_domain_one_admin_and_a_database_password(
    tmp_path: Path,
) -> None:
    file = tmp_path / "settings"
    assert run(file, "--domain", "IQ.example.com").returncode == 0
    values = read(file)
    assert values["IQ_DOMAIN"] == "iq.example.com"
    assert re.fullmatch(r"[A-Za-z0-9]{24}", values["POSTGRES_PASSWORD"])
    assert list(json.loads(values["UI_AUTH_USERS_JSON"])) == ["admin"]
    assert "ENVIRONMENT" not in values  # docker-compose.prod.yml sets it
    assert "IQ_DB_ALLOWED_NETWORKS" not in values


@pytest.mark.parametrize(
    "domain", ["https://iq.example.com", "iq.example.com/x", "a b"]
)
def test_a_domain_is_a_host_name_only(tmp_path: Path, domain: str) -> None:
    assert run(tmp_path / "settings", "--domain", domain).returncode == 2
    assert not (tmp_path / "settings").exists()


@pytest.mark.parametrize(
    ("models", "name"),
    [("anthropic-gemini", ""), ("gemini", "gemini"), ("vertex", "vertex")],
)
def test_each_choice_writes_every_variable_its_models_file_needs(
    tmp_path: Path, models: str, name: str
) -> None:
    file = tmp_path / "settings"
    run(file, "--models", models)
    text = llm.models_file(name).read_text(encoding="utf-8")
    needed = set(re.findall(r"os\.environ/([A-Z_]+)", text))
    assert needed
    assert needed <= set(read(file))
