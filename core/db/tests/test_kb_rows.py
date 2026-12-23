"""The Knowledge base's kind types match the tables' check constraints (ADR 0017 §2):
a kind added to one and not the other fails here, not on an admin's page."""

import re
from typing import get_args

from core.db.kb_rows import KbEdgeKind, KbNodeKind
from core.db.models import EDGE_KINDS, NODE_KINDS


def _listed(check: str) -> set[str]:
    return set(re.findall(r"'([a-z_]+)'", check))


def test_the_kind_types_are_the_check_constraints() -> None:
    assert set(get_args(KbNodeKind.__value__)) == _listed(NODE_KINDS)
    assert set(get_args(KbEdgeKind.__value__)) == _listed(EDGE_KINDS)
