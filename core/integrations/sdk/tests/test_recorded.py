from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path

import pytest

from inceptiq_sdk import FixtureMissing, RecordedSource


def test_reads_payloads_and_the_recording_time(toy_entry_point: EntryPoint) -> None:
    source = RecordedSource("iq_toy")
    assert source.recorded_at == datetime(2026, 11, 10, 9, tzinfo=UTC)
    assert source.json("deals.json") == [
        {
            "id": "DL-4471",
            "account": "AC-1",
            "amount_cents": 30_000_000,
            "version": "v7",
        }
    ]
    assert source.bytes("accounts.json").startswith(b"[")


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (None, "is missing"),
        (b"", "is empty"),
        (b"[]", "holds an empty value"),
        (b'[{"id": "DL-4471",', "is malformed JSON"),
    ],
)
def test_a_missing_or_empty_payload_raises(
    toy_entry_point: EntryPoint, tmp_path: Path, content: bytes | None, error: str
) -> None:
    payload = tmp_path / "iq_toy" / "recorded" / "deals.json"
    if content is None:
        payload.unlink()
    else:
        payload.write_bytes(content)
    with pytest.raises(FixtureMissing, match=f"^iq_toy: recorded/deals.json {error}"):
        RecordedSource("iq_toy").json("deals.json")


@pytest.mark.parametrize(
    ("meta", "error"),
    [
        (None, "_recorded.json is missing"),
        (
            b'{"recorded_at": "2026-11-10T09:00:00"}',
            "recorded_at: Input should have timezone",
        ),
        (b'{"recorded": "2026-11-10T09:00:00Z"}', "recorded_at: Field required"),
    ],
)
def test_the_recording_time_must_be_present_and_aware(
    toy_entry_point: EntryPoint, tmp_path: Path, meta: bytes | None, error: str
) -> None:
    path = tmp_path / "iq_toy" / "recorded" / "_recorded.json"
    if meta is None:
        path.unlink()
    else:
        path.write_bytes(meta)
    with pytest.raises(FixtureMissing, match=error):
        RecordedSource("iq_toy")
