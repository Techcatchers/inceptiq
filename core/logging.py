"""Logging facade (PRD 16): structured logs through structlog. The only way code logs.

Note: minimal. The PRD 16 fields (service, request_id, cr_id) are bound through
contextvars once the request-ID middleware lands.
"""

import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import cast

import structlog
import structlog.testing
from structlog.typing import FilteringBoundLogger


def configure_logging(*, json_format: bool, level: str = "INFO") -> None:
    """Configure once at startup: JSON lines in the cloud, readable console locally.

    The console's tracebacks are plain: the default (Rich) prints each frame's locals,
    and a local can hold a token.
    """
    renderer = (
        structlog.processors.JSONRenderer()
        if json_format
        else structlog.dev.ConsoleRenderer(
            exception_formatter=structlog.dev.plain_traceback
        )
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelNamesMapping()[level]
        ),
    )


def get_logger(name: str) -> FilteringBoundLogger:
    """Return a structured logger bound to ``name``."""
    return cast("FilteringBoundLogger", structlog.get_logger(name))


@contextmanager
def bound(**values: str | None) -> Generator[None]:
    """Add ``values`` (``cr_id``, ``run_id``, ``request_id``…) to every log line inside
    the block, in this task and the tasks it starts (PRD 16 §2)."""
    with structlog.contextvars.bound_contextvars(
        **{key: value for key, value in values.items() if value is not None}
    ):
        yield


@contextmanager
def captured() -> Generator[list[dict[str, object]]]:
    """For tests: the log lines written inside the block, with their bound values."""
    with structlog.testing.capture_logs(
        processors=[structlog.contextvars.merge_contextvars]
    ) as lines:
        yield cast("list[dict[str, object]]", lines)
