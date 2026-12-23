"""A sandbox error as a safe kind (ADR 0012 §3 check 4): what the run's problems, its
failure and Simulate may name. Pure: the error's text is read, never kept."""

import re

REASONS = {
    "timeout": "it ran longer than the sandbox allows: no endless loops",
    "cpu_limit": "it used more CPU than the sandbox allows",
    "output_too_large": "it returned more than the sandbox allows",
    "crashed": "the run stopped without a result",
    "malformed_output": "it returned something that isn't {outputs, trace}",
    "malformed_result": "it didn't return every declared output, each of its type",
}
"""The sandbox's whole-run failures and the facade's refusal, with fixed reasons."""
_CLASS = re.compile(r"[A-Za-z_]\w{0,39}")


def error_kind(error: str) -> str:
    """A sandbox error as a safe kind: a whole-run failure, or the exception's class
    name. Never the error's text, which the code wrote and a record can steer."""
    head = error.split(":", 1)[0].strip()
    if head in REASONS:
        return head
    if error.startswith("malformed result"):
        return "malformed_result"
    return head if _CLASS.fullmatch(head) else "error"
