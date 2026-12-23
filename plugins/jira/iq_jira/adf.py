"""Atlassian's document format to plain text (ADR 0011 §2), in code: paragraphs,
headings, lists, code blocks, quotes, tables, and the inline nodes that carry text
(mentions, emoji, links, dates, status). Anything else is its children's text, or
nothing: media, for one, is never read. Pure; no network.
"""

from pydantic import JsonValue

_PARAGRAPHS = frozenset({"doc", "blockquote", "panel", "expand", "nestedExpand"})
"""Containers whose children are blocks, a blank line apart."""
_LINES = frozenset({"listItem", "tableCell", "tableHeader", "table", "layoutColumn"})
"""Containers whose children go one per line."""
_INLINE = {"mention": "text", "emoji": "text", "status": "text", "date": "timestamp"}
"""Inline nodes and the attr that holds their text."""
_CARDS = frozenset({"inlineCard", "blockCard", "embedCard"})
_JOIN = (
    {"tableRow": " | "}
    | dict.fromkeys(_PARAGRAPHS, "\n\n")
    | dict.fromkeys(_LINES, "\n")
)
"""How each container joins its children's text; any other joins them as they are."""


def _children(node: dict[str, JsonValue]) -> list[JsonValue]:
    content = node.get("content")
    return content if isinstance(content, list) else []


def _attr(node: dict[str, JsonValue], name: str) -> str:
    attrs = node.get("attrs")
    value = attrs.get(name) if isinstance(attrs, dict) else None
    return str(value) if isinstance(value, str | int) else ""


def _list(node: dict[str, JsonValue], depth: int, *, ordered: bool) -> str:
    lines: list[str] = []
    for number, item in enumerate(_children(node), start=1):
        marker = f"{number}. " if ordered else "- "
        lines.append("  " * depth + marker + _text(item, depth + 1).lstrip())
    return "\n".join(lines)


def _leaf(kind: str, node: dict[str, JsonValue]) -> str | None:
    """A node with no children worth reading: its text; ``None`` for any other."""
    if kind == "text":
        text = node.get("text")
        return text if isinstance(text, str) else ""
    if kind in _CARDS:
        return _attr(node, "url")
    if kind in _INLINE:
        return _attr(node, _INLINE[kind])
    return {"hardBreak": "\n", "rule": "---"}.get(kind)


def _text(node: JsonValue, depth: int = 0) -> str:
    if not isinstance(node, dict):
        return ""
    kind = str(node.get("type"))
    if (leaf := _leaf(kind, node)) is not None:
        return leaf
    if kind in ("bulletList", "orderedList"):
        return _list(node, depth, ordered=kind == "orderedList")
    parts = [t for child in _children(node) if (t := _text(child, depth))]
    if kind == "heading":
        level = _attr(node, "level")
        return "#" * (int(level) if level.isdigit() else 1) + " " + "".join(parts)
    if kind == "codeBlock":
        return "```\n" + "".join(parts) + "\n```"
    return _JOIN.get(kind, "").join(parts)


def to_text(document: JsonValue, limit: int) -> str:
    """``document`` as plain text, at most ``limit`` characters. ``None`` (no
    description) is ``""``; so is a plain string, which v3 never sends."""
    return _text(document).strip()[:limit]
