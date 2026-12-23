"""The storage emulator for integration tests (ADR 0018 §9): compose's at
``localhost:4443`` unless ``STORAGE_EMULATOR_HOST`` says otherwise. Each test gets a
bucket of its own, made through the emulator's JSON API (no code creates buckets)."""

import os
import uuid

import pytest

from core import http
from core.blobs import Bucket

EMULATOR = os.environ.get("STORAGE_EMULATOR_HOST") or "http://localhost:4443"


async def new_bucket(monkeypatch: pytest.MonkeyPatch) -> Bucket:
    """A fresh, empty bucket on the emulator."""
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)
    name = f"iq-test-{uuid.uuid4().hex[:12]}"
    made = await http.send(
        "POST", f"{EMULATOR}/storage/v1/b", headers={}, json_body={"name": name}
    )
    assert made.status == 200, made.status
    return Bucket(name, bundled=True)
