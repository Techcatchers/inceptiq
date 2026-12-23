"""The object-storage facade's error mapping and guards (ADR 0018 §1), against a fake
library bucket: every error becomes a ``BlobError`` of its kind with a fixed message
that never holds the object's name, the bucket or the library's text."""

from collections.abc import Callable
from pathlib import Path

import pytest
import requests

from core import blobs
from core.blobs import BlobError, BlobMissing, Bucket

NAME = "p1/c1/octo__secret-repo/" + "a" * 40 + "/ix/text.db"
BUCKET = "acme-private-bucket"
SAID = "the library's own words about octo__secret-repo"
"""What every raised library error says: none of it may reach our message."""


class Raising:
    """A library bucket (and its object handles) whose every call raises ``exc``."""

    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def blob(self, name: str) -> Raising:
        del name
        return self

    def _raise(self, *args: object, **kwargs: object) -> None:
        del args, kwargs
        raise self.exc

    list_blobs = upload_from_filename = download_to_filename = exists = delete = _raise


def bucket(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> Bucket:
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://127.0.0.1:1")
    made = Bucket(BUCKET, bundled=True)  # no call is made until a method runs
    monkeypatch.setattr(made, "_bucket", Raising(exc))
    return made


def corrupt() -> Exception:
    return blobs.DataCorruption(None, SAID)


ROWS: list[tuple[Callable[[], Exception], str]] = [
    (lambda: blobs.api.Forbidden(SAID), "denied"),
    (lambda: blobs.api.Unauthorized(SAID), "denied"),
    (lambda: blobs.auth.DefaultCredentialsError(SAID), "denied"),
    (lambda: blobs.auth.RefreshError(SAID), "denied"),
    (lambda: requests.exceptions.ReadTimeout(SAID), "timeout"),
    (lambda: requests.exceptions.ConnectTimeout(SAID), "timeout"),
    (lambda: blobs.api.ServiceUnavailable(SAID), "unavailable"),
    (lambda: blobs.api.InternalServerError(SAID), "unavailable"),
    (lambda: blobs.api.TooManyRequests(SAID), "unavailable"),
    (lambda: blobs.api.RetryError(SAID, None), "unavailable"),
    (lambda: requests.exceptions.ConnectionError(SAID), "unavailable"),
    (corrupt, "corrupt"),
]


def _clean(err: BlobError) -> None:
    text = str(err)
    for leak in (NAME, BUCKET, "octo", "secret", SAID):
        assert leak not in text


@pytest.mark.parametrize(("make", "kind"), ROWS)
def test_every_library_error_maps_to_its_kind_with_a_fixed_message(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    make: Callable[[], Exception],
    kind: str,
) -> None:
    src = tmp_path / "src"
    src.write_bytes(b"x")
    calls: list[Callable[[Bucket], object]] = [
        lambda b: b.check(),
        lambda b: b.put_file(NAME, src),
        lambda b: b.get_file(NAME, tmp_path / "out" / "text.db"),
        lambda b: b.exists(NAME),
        lambda b: b.delete_prefix("p1/"),
    ]
    for call in calls:
        with pytest.raises(BlobError) as caught:
            call(bucket(monkeypatch, make()))
        assert caught.value.kind == kind
        # nothing of the library's (its URL, bucket or key) rides along in the chain
        assert caught.value.__cause__ is None
        assert caught.value.__context__ is None
        _clean(caught.value)


def test_not_found_is_the_objects_or_the_buckets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    gone = blobs.api.NotFound(SAID)
    with pytest.raises(BlobMissing) as missing:
        bucket(monkeypatch, gone).get_file(NAME, tmp_path / "text.db")
    _clean(missing.value)
    assert not bucket(monkeypatch, gone).exists(NAME)
    src = tmp_path / "src"
    src.write_bytes(b"x")
    calls: list[Callable[[Bucket], object]] = [
        lambda b: b.check(),
        lambda b: b.put_file(NAME, src),
    ]
    for call in calls:
        with pytest.raises(BlobError, match="the bucket doesn't exist") as no_bucket:
            call(bucket(monkeypatch, gone))
        assert no_bucket.value.kind == "unavailable"
        _clean(no_bucket.value)


def test_a_create_only_put_that_finds_the_object_is_not_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    src = tmp_path / "src"
    src.write_bytes(b"x")
    existed = bucket(monkeypatch, blobs.api.PreconditionFailed(SAID))
    assert existed.put_file(NAME, src) is False


def test_a_failed_download_leaves_nothing_behind(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dest = tmp_path / "cache" / "text.db"
    dest.parent.mkdir()
    dest.write_bytes(b"old")
    with pytest.raises(BlobError):
        bucket(monkeypatch, blobs.api.ServiceUnavailable(SAID)).get_file(NAME, dest)
    assert [p.name for p in dest.parent.iterdir()] == ["text.db"]
    assert dest.read_bytes() == b"old"


def test_the_emulator_is_refused_outside_development(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://127.0.0.1:1")
    with pytest.raises(RuntimeError, match="outside ENVIRONMENT=development"):
        Bucket(BUCKET, bundled=False)
    Bucket(BUCKET, bundled=True)  # development may
