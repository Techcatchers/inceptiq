"""What a connection is opened with and what its verbs take (PRD 04 §2.1, ADR 0001 §2):
its mode, settings, secrets and verb inputs, and the health it reports."""

from enum import StrEnum

from pydantic import AwareDatetime, Field

from inceptiq_sdk.records import Record, Str1


class Mode(StrEnum):
    """How a connection reads its system. It is set in config and never switches itself."""

    LIVE = "live"
    RECORDED = "recorded"


class ConnectionConfig(Record):
    """A connection's settings. Plugins subclass it to add their own fields.

    ``mode`` is live unless a caller says otherwise: deployment settings may never set
    it (ADR 0003 §1), and only the testkit's contract tests open recorded payloads.
    """

    mode: Mode = Mode.LIVE


class Credentials(Record):
    """A connection's secrets. Plugins subclass it; their fields are ``SecretStr``."""


class Scope(Record):
    """The input to ``export_config``: what to export. Plugins subclass it.

    Core fills ``resources`` from a project's scope (ADR 0002 §6), one per call, so it
    can build any plugin's scope.
    """

    resources: list[Str1] = Field(default_factory=list[str])


class Query(Record):
    """The input to ``export_transactions``. Plugins subclass it to add filters."""

    since: AwareDatetime | None = None
    until: AwareDatetime | None = None


class ProbeInput(Record):
    """The input to ``probe``. Plugins subclass it."""


class Health(Record):
    """The result of a health check. ``mode`` always says which mode answered."""

    ok: bool
    mode: Mode
    detail: str = ""
    """Shown to every role: never a login, email, account or tenant name."""
    expires_at: AwareDatetime | None = None
