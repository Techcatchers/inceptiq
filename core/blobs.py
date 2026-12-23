"""The object-storage facade (ADR 0018 §1): Cloud Storage through
``google-cloud-storage``, the only module that imports it (an import contract).

Synchronous, as the library is: callers run it with ``asyncio.to_thread``. It knows
nothing about code indexes. With ``STORAGE_EMULATOR_HOST`` set (the bundled store,
``fake-gcs``) the client is anonymous, and only a caller that allows it may use it:
development, or a one-server install that says so (``IQ_INDEX_BUNDLED_STORE``). Unset,
it uses Application Default Credentials.

Every library or transport error becomes a :class:`BlobError` whose message is fixed
text for its kind, raised with no cause or context: never the object's name, the bucket,
a URL or the library's message, so it is safe in a status, a stored run, a log and a
failed job's traceback.
"""

# The library is partly typed: its handles' members are checked at runtime, here.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false, reportUnknownArgumentType=false, reportMissingTypeStubs=false

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import requests
from google.api_core import exceptions as api
from google.auth import exceptions as auth
from google.auth.credentials import AnonymousCredentials
from google.cloud import storage
from google.cloud.storage.exceptions import DataCorruption
from google.cloud.storage.retry import DEFAULT_RETRY

type Kind = Literal["unavailable", "denied", "timeout", "corrupt", "missing"]
SHORT_S = 10
"""``check``, ``exists`` and each ``delete_prefix`` call."""
TRANSFER_S = (10, 300)
"""``put_file`` and ``get_file``: connect, read; a 58-MB file on a slow link."""
RETRY_S = 30.0
"""The library's retries of one call stop here (its default is 120 s), so a store that
doesn't answer fails a reader in tens of seconds."""
_RETRY = DEFAULT_RETRY.with_timeout(RETRY_S)
EMULATOR_PROJECT = "iq-local"
_TEXT: dict[Kind, str] = {
    "unavailable": "storage is unavailable",
    "denied": "storage refused access",
    "timeout": "storage timed out",
    "corrupt": "a stored object failed its checksum",
    "missing": "the object doesn't exist",
}
NO_BUCKET = "the bucket doesn't exist"


class BlobError(Exception):
    """A storage call failed; ``kind`` says how. The message is fixed text."""

    def __init__(self, kind: Kind, message: str | None = None) -> None:
        super().__init__(message or _TEXT[kind])
        self.kind: Kind = kind


class BlobMissing(BlobError):  # noqa: N818 - ADR 0018 §1 names it
    """No object by that name."""

    def __init__(self) -> None:
        super().__init__("missing")


_DENIED = (
    api.Forbidden,
    api.Unauthorized,
    auth.DefaultCredentialsError,
    auth.RefreshError,
)
_UNAVAILABLE = (api.GoogleAPIError, auth.GoogleAuthError, requests.RequestException)
"""ServiceUnavailable, InternalServerError, TooManyRequests, RetryError, a connection
error, and anything else the store or its transport raised."""


def _error(exc: Exception, *, bucket_call: bool) -> BlobError | None:
    """The library's error as a :class:`BlobError`; ``None`` for anything else. A
    ``NotFound`` is the object's, or with ``bucket_call`` the bucket's."""
    if isinstance(exc, api.NotFound):
        return BlobError("unavailable", NO_BUCKET) if bucket_call else BlobMissing()
    if isinstance(exc, _DENIED):
        return BlobError("denied")
    if isinstance(exc, DataCorruption):
        return BlobError("corrupt")
    if isinstance(exc, requests.exceptions.Timeout):  # ConnectTimeout is both
        return BlobError("timeout")
    if isinstance(exc, _UNAVAILABLE):
        return BlobError("unavailable")
    return None


def _call[T](fn: Callable[[], T], *, bucket_call: bool = False) -> T:
    """``fn()``, its library errors raised as :class:`BlobError` outside the handler,
    so the original (with its URL, bucket and key) is neither cause nor context."""
    try:
        return fn()
    except Exception as exc:
        mapped = _error(exc, bucket_call=bucket_call)
        if mapped is None:
            raise
    raise mapped


class Bucket:
    """One bucket. Object handles are made with ``bucket.blob(name)`` and never reloaded
    before a download: a reloaded handle carries the emulator's ``mediaLink``, built
    from its public host, which a container can't reach."""

    def __init__(self, name: str, *, bundled: bool) -> None:
        """Raises:
        RuntimeError: ``STORAGE_EMULATOR_HOST`` is set and ``bundled`` is false.
        BlobError: ``denied`` when there are no credentials.
        """
        if os.environ.get("STORAGE_EMULATOR_HOST"):
            if not bundled:
                msg = (
                    "STORAGE_EMULATOR_HOST is set outside ENVIRONMENT=development: set "
                    "IQ_INDEX_BUNDLED_STORE=true to keep the code index on this server"
                )
                raise RuntimeError(msg)
            client = storage.Client(
                project=EMULATOR_PROJECT, credentials=AnonymousCredentials()
            )
        else:
            client = _call(storage.Client)
        self._bucket = client.bucket(name)

    def check(self) -> None:
        """Boot, and a download's 404: list at most one object, so a missing bucket,
        permission or credential raises now."""

        def first() -> None:
            listed = self._bucket.list_blobs(
                max_results=1, timeout=SHORT_S, retry=_RETRY
            )
            for _ in listed:
                break

        _call(first, bucket_call=True)

    def put_file(self, name: str, src: Path) -> bool:
        """Upload ``src`` create-only: ``False`` when ``name`` already existed (the
        store refused the overwrite, 412), which is not an error. A 404 here is the
        bucket's: an upload never needs the object to exist."""

        def upload() -> bool:
            try:
                self._bucket.blob(name).upload_from_filename(
                    str(src),
                    if_generation_match=0,
                    timeout=TRANSFER_S,  # pyright: ignore[reportArgumentType] - documented: (connect, read)
                    retry=_RETRY,  # safe to retry: the precondition makes it idempotent
                )
            except api.PreconditionFailed:
                return False
            return True

        return _call(upload, bucket_call=True)

    def get_file(self, name: str, dest: Path) -> int:
        """Download ``name`` to ``dest``, whole or not at all: into a unique file
        beside it, flushed to disk, then renamed over it. Returns its bytes.

        Raises:
            BlobMissing: No such object, or no bucket: a download can't tell, so
                :meth:`check` does.
            BlobError: Any other storage failure; nothing is left behind.
            OSError: The local disk failed; nothing is left behind.
        """
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
        os.close(fd)
        try:
            _call(
                lambda: self._bucket.blob(name).download_to_filename(
                    tmp,
                    timeout=TRANSFER_S,  # pyright: ignore[reportArgumentType] - documented: (connect, read)
                    retry=_RETRY,
                )
            )
            with Path(tmp).open("rb+") as written:
                os.fsync(written.fileno())  # a crash after the rename can't truncate it
            size = Path(tmp).stat().st_size
            Path(tmp).replace(dest)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return size

    def exists(self, name: str) -> bool:
        try:
            return _call(
                lambda: self._bucket.blob(name).exists(timeout=SHORT_S, retry=_RETRY)
            )
        except BlobMissing:  # the library answers a 404 itself; this is a backstop
            return False

    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under ``prefix``; returns how many went.

        Note: one call per object; batch them if a purge ever gets slow."""
        names: list[str] = _call(
            lambda: [
                b.name
                for b in self._bucket.list_blobs(
                    prefix=prefix, timeout=SHORT_S, retry=_RETRY
                )
            ],
            bucket_call=True,
        )
        deleted = 0
        for name in names:
            try:
                _call(
                    lambda n=name: self._bucket.blob(n).delete(
                        timeout=SHORT_S, retry=_RETRY
                    )
                )
            except BlobMissing:
                continue  # gone already: another purge, or the lifecycle rule
            deleted += 1
        return deleted
