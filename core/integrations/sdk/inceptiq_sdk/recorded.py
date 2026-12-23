"""Recorded mode's source (ADR 0001 §7): raw payloads shipped inside the plugin package.

A plugin's mapping (raw payload -> records) is the same in both modes; recorded mode
swaps only the source. Payloads live in ``<package>/recorded/``, and
``_recorded.json`` (``{"recorded_at": "<RFC 3339>"}``) supplies every record's
``observed_at``. They are synthetic or scrubbed (PRD 13 §6).
"""

import builtins
import json
from importlib.resources import files

from pydantic import AwareDatetime, JsonValue, ValidationError

from inceptiq_sdk.errors import FixtureMissing, describe
from inceptiq_sdk.records import Record

RECORDED_DIR = "recorded"
META_FILE = "_recorded.json"


class _Meta(Record):
    recorded_at: AwareDatetime


class RecordedSource:
    """Reads a plugin's recorded payloads. It never returns an empty result.

    Args:
        package: The plugin's top package, for example ``__name__`` in its
            ``__init__.py``.

    Raises:
        FixtureMissing: ``_recorded.json`` is missing, empty or invalid.
    """

    def __init__(self, package: str) -> None:
        self._package = package
        self._root = files(package) / RECORDED_DIR
        try:
            meta = _Meta.model_validate(self.json(META_FILE))
        except ValidationError as exc:
            msg = f"{package}: {RECORDED_DIR}/{META_FILE}: {describe(exc)}"
            raise FixtureMissing(msg) from exc
        self.recorded_at = meta.recorded_at

    def bytes(self, name: str) -> builtins.bytes:
        """Return ``recorded/<name>`` as bytes.

        Raises:
            FixtureMissing: The file is missing or empty.
        """
        try:
            data = (self._root / name).read_bytes()
        except OSError as exc:
            msg = f"{self._package}: {RECORDED_DIR}/{name} is missing"
            raise FixtureMissing(msg) from exc
        if not data:
            msg = f"{self._package}: {RECORDED_DIR}/{name} is empty"
            raise FixtureMissing(msg)
        return data

    def json(self, name: str) -> JsonValue:
        """Return ``recorded/<name>`` parsed as JSON.

        Raises:
            FixtureMissing: The file is missing, malformed, or holds an empty value.
        """
        try:
            data: JsonValue = json.loads(self.bytes(name))
        except ValueError as exc:  # JSONDecodeError, or bytes that aren't text
            msg = f"{self._package}: {RECORDED_DIR}/{name} is malformed JSON: {exc}"
            raise FixtureMissing(msg) from exc
        if not data:
            msg = f"{self._package}: {RECORDED_DIR}/{name} holds an empty value"
            raise FixtureMissing(msg)
        return data
