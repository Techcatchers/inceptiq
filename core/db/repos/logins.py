"""Login strings: how a handle is stored, and the name a new person is shown by.

Both places a person row is created (``business_users._person``, from the business
adding a user, and ``profile.ensure_person``, from a first sign-in) name the row
through ``display_name_for``, so an email login doesn't become a display name that
repeats the address: the account menu shows the name over the login.
"""

import re

_WORDS = re.compile(r"[._\s]+")
"""What separates a local part's words. ``-`` isn't one: it belongs to the name it is
written in (``mary-jane``). Nor is ``+``: a sub-addressed login (``priya+test@``) is
one word, so its tag is never read as a surname."""


def as_login(handle: str) -> str:
    """The login a handle is stored as: trimmed, and lowercased when it's an email."""
    trimmed = handle.strip()
    return trimmed.lower() if "@" in trimmed else trimmed


def _capitalised(word: str) -> str:
    """The word's first letter, and the first after each ``-``, in upper case; the rest
    of it as typed, so ``McDonald`` keeps its capital and ``o'brien`` gains none it
    wasn't written with."""
    return "-".join(part[:1].upper() + part[1:] for part in word.split("-"))


def display_name_for(login: str) -> str:
    """The name a person created from ``login`` is shown by.

    A login that isn't an email address is its own name, unchanged (``admin``,
    ``comp``). An email login's name is its local part's words, each capitalised:
    ``maria.lopez@example.com`` is "Maria Lopez" and ``arjun.k@example.com`` is
    "Arjun K".

    A local part of one word is no name we can tell: ``hr@``, ``admin@``, ``jordan2@``
    and ``it-support@`` all look alike, so it is shown as it was typed rather than bent
    into "Hr". A local part with no letter at all (``2026.07@``) is left the same way.
    """
    local, at, _domain = login.partition("@")
    if not at:
        return login
    words = [word for word in _WORDS.split(local) if word]
    if len(words) < 2 or not any(char.isalpha() for char in local):
        return local or login
    return " ".join(_capitalised(word) for word in words)
