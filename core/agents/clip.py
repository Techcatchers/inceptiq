"""Display prose over its cap is clipped, never refused (PROTOLAB 0.6.1, CR-1062's
SIM-0036: a ``change.why`` over 200 characters, on both replies, lost Run 2). A reason,
a line or a title is text for people, not a result: at the last word before its cap,
with no ellipsis. Pure; agent-neutral, so the runtime counts clips
without importing an agent. IDs, refs, code, params and values never use it.

The runtime puts a fresh list under ``CLIPPED`` in each reply's validation context, so
only the accepted reply's clips are counted: the field names, never the text."""

from collections.abc import Callable, Mapping
from typing import cast

from pydantic import BeforeValidator, ValidationInfo

CLIPPED = "clipped"
"""The validation context's key for the names of the fields clipped."""
_TRAILING = " \t\n,;:-"


def clip(text: str, cap: int) -> str:
    """``text`` cut at its last word boundary at or before ``cap`` characters, its
    trailing space and punctuation dropped; a word longer than ``cap`` is cut at it."""
    if len(text) <= cap:
        return text
    head = text[: cap + 1]
    cut = max(head.rfind(" "), head.rfind("\n"), head.rfind("\t"))
    kept = (text[:cut] if cut > 0 else text[:cap]).rstrip(_TRAILING)
    return kept or text[:cap]


def clipping(cap: int) -> BeforeValidator:
    """A field's validator: a string over ``cap`` is clipped, and its field's name
    noted in the context's ``CLIPPED`` list when there is one."""

    def validate(value: object, info: ValidationInfo) -> object:
        if not isinstance(value, str) or len(value) <= cap:
            return value
        context = cast("Mapping[str, object] | None", info.context)
        seen = context.get(CLIPPED) if isinstance(context, Mapping) else None
        if isinstance(seen, list):
            cast("list[str]", seen).append(info.field_name or "?")
        return clip(value, cap)

    hook: Callable[[object, ValidationInfo], object] = validate
    return BeforeValidator(hook)
