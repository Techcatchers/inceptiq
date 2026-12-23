"""Rule 9 (AGENTS.md, ADR 0011 §8): core's code, prompts and tests never name the
ticket system's vendor; its words live in its plugin and the web catalog. Core sees a
category (``tickets``), the SDK's kinds and an opaque filter."""

import re
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
VENDOR = re.compile(r"jira|atlassian", re.IGNORECASE)
TEXT = {".py", ".md", ".txt", ".yaml", ".yml", ".toml", ".json", ".j2"}


def test_core_never_names_the_ticket_vendor() -> None:
    found = [
        f"{path.relative_to(CORE)}:{number}"
        for path in sorted(CORE.rglob("*"))
        if path.suffix in TEXT
        and path != Path(__file__).resolve()
        and "__pycache__" not in path.parts
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if VENDOR.search(line)
    ]
    assert found == []


ENGINES = re.compile(r"mysql|mariadb", re.IGNORECASE)
"""ADR 0013 §11: the database plugin's engines live in its plugin and the web catalog.
Postgres and SQLite aren't searched: they are core's own stores (``core.db``, the code
index). The SDK's own tests exercise its SQL facade on a real engine."""
SDK_TESTS = CORE / "integrations" / "sdk" / "tests"


def test_core_never_names_a_database_engine_it_doesnt_run_itself() -> None:
    found = [
        f"{path.relative_to(CORE)}:{number}"
        for path in sorted(CORE.rglob("*"))
        if path.suffix in TEXT
        and path != Path(__file__).resolve()
        and "__pycache__" not in path.parts
        and not path.is_relative_to(SDK_TESTS)
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if ENGINES.search(line)
    ]
    assert found == []


STORAGE = re.compile(
    r"\bGCS\b|Cloud Storage|fake-gcs|google\.cloud|google-cloud-storage"
)
"""ADR 0018 rule 9: the object store and its library are named only by its facade,
the settings' docstrings and the dependency; everything else says "storage"."""
NAMES_STORAGE = {CORE / "blobs.py", CORE / "settings.py", CORE / "pyproject.toml"}


def test_only_the_storage_facade_names_the_object_store() -> None:
    found = [
        f"{path.relative_to(CORE)}:{number}"
        for path in sorted(CORE.rglob("*"))
        if path.suffix in TEXT
        and path not in NAMES_STORAGE
        and path != Path(__file__).resolve()
        and "__pycache__" not in path.parts
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if STORAGE.search(line)
    ]
    assert found == []
