"""Requests' search: the words, and
where a row matched that its title doesn't show. ``crs.list_crs`` narrows the rows in
SQL first, by the same rules; this only says where. Pure."""

import re

from core.cr.list_schemas import Match
from core.db.cr_rows import CrRow
from core.db.repos.crs import CR_DIGITS

BEFORE, AFTER = 48, 64
"""The snippet's reach round the hit: about 120 characters in all."""


def words(q: str | None) -> list[str]:
    """Each word once, as typed: every one must hit the row."""
    return list(dict.fromkeys((q or "").split()))


def _in(word: str, value: str | None) -> bool:
    return bool(value) and word.casefold() in (value or "").casefold()


def _id_hit(word: str, cr_id: str) -> bool:
    found = CR_DIGITS.fullmatch(word)
    return found is not None and cr_id.removeprefix("CR-").startswith(found.group(1))


def _key_hit(word: str, key: str | None) -> bool:
    return key is not None and key.upper() == word.upper()


def snippet(text: str, word: str) -> str:
    """About 120 characters of ``text`` round ``word``'s first hit, its whitespace
    folded, cut on word boundaries, with "…" on a side that was cut."""
    flat = " ".join(text.split())
    hit = re.search(re.escape(word), flat, re.IGNORECASE)
    at, size = (hit.start(), len(hit.group())) if hit else (0, 0)
    budget = (
        BEFORE + size + AFTER
    )  # shifted to the side with room: a short text is whole
    start = max(0, min(at - BEFORE, len(flat) - budget))
    end = min(len(flat), start + budget)
    if start > 0 and flat[start - 1] != " ":  # forward to a word's start
        space = flat.find(" ", start, at)
        start = space + 1 if space >= 0 else start  # one long word: cut it
    if end < len(flat) and flat[end] != " ":  # back to a word's end
        space = flat.rfind(" ", at + size, end)
        end = space if space >= 0 else end
    cut = flat[start:end].strip()
    return f"{'…' if start > 0 else ''}{cut}{'…' if end < len(flat) else ''}"


def match(cr: CrRow, owner: str, ws: list[str]) -> Match | None:
    """Null when the title or the ID shows every hit. Otherwise the request's words
    (a word only they hold), then the ticket key, then who raised it."""
    hidden = [w for w in ws if not _in(w, cr.title) and not _id_hit(w, cr.id)]
    worded = [w for w in hidden if not _key_hit(w, cr.external_key) and _in(w, cr.text)]
    if worded:
        return Match(field="text", snippet=snippet(cr.text, worded[0]))
    if any(_key_hit(w, cr.external_key) for w in hidden):
        return Match(field="external_key", snippet=None)
    if any(_in(w, owner) for w in hidden):
        return Match(field="owner", snippet=None)
    return None
