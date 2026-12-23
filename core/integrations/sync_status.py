"""What a failed sync stores and logs (ADR 0005 §5, ADR 0006 §5, ADR 0011 §3): a fixed
text per kind, and a reason code for the kinds that have them (planning models and
ticket projects). Never a plugin's message, a command's output or a system's data.
"""

from typing import Literal

from pydantic import JsonValue

from core import indexer, llm, workspace
from core.blobs import BlobError
from core.integrations import (
    plan_sync,
    service,
    table_sync,
    ticket_intake,
    ticket_sync,
)
from core.integrations.tokens import ReconnectNeeded
from inceptiq_sdk import PluginError

type Kind = Literal["repo", "model", "tickets", "table"]
"""What a resource is, by its plugin's category: code, planning, tickets or a
database (ADR 0013 §6)."""
TRANSIENT = frozenset({"rate_limited", "intake_failed", "upstream"})
"""A ticket project's failures that keep its cursor (``sha``, ``indexer``): the next
tick, 30 s later, retries incrementally rather than reading the whole project."""


def error_text(exc: Exception) -> str:
    """What a repo's status shows: a fixed text per kind (git's and the indexer's with
    their exit code), never a plugin's message or a command's output."""
    if isinstance(exc, ReconnectNeeded):
        return "the connection needs a reconnect"
    if isinstance(exc, PluginError):
        return service.failure(exc)
    if isinstance(exc, BlobError):  # ADR 0018 §3: the upload, or asking the bucket
        return f"the code index couldn't be stored or checked ({exc.kind})"
    if isinstance(exc, workspace.WorkspaceError | indexer.IndexerError):
        return str(exc).partition(":")[0]  # "git fetch failed (128)", never stderr
    return f"the sync failed ({type(exc).__name__})"


def error_kind(exc: Exception) -> str:
    """The logged ``error_kind``: an embedding failure's or a failed ticket hand-over's
    cause (``TimeoutError``, the provider's error, the CR loop's), so the log says what
    failed, not only that it did."""
    wrapped = llm.EmbedError | ticket_intake.IntakeFailedError
    if isinstance(exc, wrapped) and exc.__cause__ is not None:
        return type(exc.__cause__).__name__
    return type(exc).__name__


def failed(error: str) -> dict[str, JsonValue]:
    """A failure clears ``sha`` and ``indexer``: the next run reads everything again."""
    return {"status": "failed", "error": error, "sha": None, "indexer": None}


def failed_with(kind: Kind, code: str) -> dict[str, JsonValue]:
    """A model's or a ticket project's failure by its reason code, with its fixed
    text."""
    reasons = plan_sync.REASONS if kind == "model" else ticket_sync.REASONS
    return failed(reasons[code]) | {"reason": code}


def failure(kind: Kind, exc: Exception) -> dict[str, JsonValue]:
    """The status a failed run stores."""
    if kind == "table":
        code = table_sync.error_code(exc)
        return failed(table_sync.REASONS[code]) | {"error_code": code}
    if kind == "model":
        return failed_with(kind, plan_sync.reason(exc))
    if kind == "tickets":
        code = ticket_sync.reason(exc)
        status = failed_with(kind, code)
        if code in TRANSIENT:  # the status patch merges: the cursor stays
            return {k: v for k, v in status.items() if k not in {"sha", "indexer"}}
        return status
    return failed(error_text(exc))


def stopped(kind: Kind, *, timed_out: bool) -> dict[str, JsonValue]:
    """The status a cancelled run stores: the job's timeout, or the worker stopping."""
    if kind == "repo":
        return failed("timed out" if timed_out else "the worker stopped")
    if kind == "table":
        code = "timeout" if timed_out else None
        return failed("timed out" if timed_out else "the worker stopped") | {
            "error_code": code
        }
    return failed_with(kind, "timed_out" if timed_out else "worker_stopped")
