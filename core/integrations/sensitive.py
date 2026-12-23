"""Personal-data marks (ADR 0013 §7, approved design answer 2):
which columns are personal. A marked column never sends its code list,
or any value, to a model (``table_read.table_list``); rows and samples are stored and
read as they are, samples for admins only.

**Suggested** by the column's name, split into parts on ``_``, spaces and case: contact
details, government and financial IDs, birth, special categories, and names (``first``
… ``surname`` with ``name``, a bare ``name`` in a person-like table, or ``name`` beside a
person-like word). **Also suggested:** a column whose foreign key points at a column
that is marked, by its name or by an admin (one hop). An admin's mark
(``IntegrationScope.marks``) wins over the suggestion either way.

**Keys are never suggested** (``KEYS_ARE_NEVER_SUGGESTED``): an admin marks one by
hand.
"""

import re
from collections.abc import Iterable, Mapping, Sequence

from inceptiq_sdk.tables import Column, ColumnRef, split_ref

CONTACT = {"email", "phone", "mobile", "address", "street", "postcode", "zip", "ip"}
IDS = {"ssn", "passport", "licence", "license", "iban", "card", "cvv"}
PAIRED_IDS = {("national", "id"), ("tax", "id")}
BIRTH = {"dob", "birth", "birthday", "birthdate"}
SPECIAL = {"gender", "sex", "race", "ethnicity", "religion", "health", "medical"}
NAME_PARTS = {"first", "last", "full", "middle", "given", "family"}
PEOPLE = {"person", "user", "employee", "rep", "contact", "member", "staff"}
WORDS = CONTACT | IDS | BIRTH | SPECIAL | {"surname"}
_PART = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")

type Marks = Mapping[tuple[str, str], bool]
"""An admin's marks: ``(table ref, column)`` → personal or not."""


def parts(name: str) -> list[str]:
    """``customerEmail_ID`` → ``["customer", "email", "id"]``; plurals as singular."""
    found = [p.lower() for p in _PART.findall(name)]
    return [
        p[:-1] if p.endswith("s") and len(p) > 3 and p[:-1] in PEOPLE else p
        for p in found
    ]


def _names_a_person(table: str, column: list[str]) -> bool:
    if "name" not in column:
        return False
    if "surname" in column or NAME_PARTS & set(column) or PEOPLE & set(column):
        return True
    return column == ["name"] and bool(PEOPLE & set(parts(split_ref(table)[1])))


def by_name(table: str, column: str) -> bool:
    """Whether the column's name says it holds personal data."""
    words = parts(column)
    if WORDS & set(words):
        return True
    if any(a in words and b in words for a, b in PAIRED_IDS):
        return True
    return _names_a_person(table, words)


KEYS_ARE_NEVER_SUGGESTED = True
"""A key is an identifier the simulation joins and filters on (a rep's ``R-017``), so
the heuristic never suggests one: not a primary key by its name, and not a foreign
key by its target's name (a foreign key's target is a key). An admin may still mark
either, and a foreign key into a column an admin marked is suggested. Set it to
``False`` to go back to ADR 0013 §7 as first written."""


def marked(table: str, column: str, marks: Marks) -> bool:
    """A column's mark without following foreign keys: the admin's, else its name's."""
    return marks.get((table, column), by_name(table, column))


def suggested(
    table: str, column: Column, marks: Marks, primary_key: Sequence[str] = ()
) -> bool:
    """The heuristic's value: by name, or a foreign key into a marked column."""
    if KEYS_ARE_NEVER_SUGGESTED and column.name in primary_key:
        return False
    if by_name(table, column.name):
        return True
    ref: ColumnRef | None = column.references
    if ref is None:
        return False
    if KEYS_ARE_NEVER_SUGGESTED:
        return marks.get((ref.table, ref.column), False)
    return marked(ref.table, ref.column, marks)


def sensitive(
    table: str, columns: Iterable[Column], marks: Marks, primary_key: Sequence[str] = ()
) -> dict[str, bool]:
    """Each column's final mark: the admin's, else the suggestion."""
    return {
        c.name: marks.get((table, c.name), suggested(table, c, marks, primary_key))
        for c in columns
    }
