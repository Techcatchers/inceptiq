"""Check 9's database rule (CR-1061 / SIM-0027, 21 Nov): a frame proposes database tables
or columns only where a database is connected (``<tables>`` sent) or a code slice holds
a data model; otherwise it is refused, saying to put the change in the code instead.
Planning structure is unaffected."""

from dataclasses import replace

import pytest

from core.agents.protolab.accept import frame_problems
from core.agents.protolab.pieces import Piece
from core.agents.protolab.structure_check import (
    NO_DATABASE,
    Known,
    data_model,
    structure_problems,
)
from core.agents.protolab.tests.test_structure import PLAN, TABLES, framed
from core.agents.protolab.tests.world import INPUTS, SLICE, SYSTEM

LANGUAGES = {
    "database": {
        "tables": [
            {"name": "song_languages", "key": ["result_url"], "why": "Languages"}
        ],
        "columns": [
            {
                "table": "song_languages",
                "name": "result_url",
                "type": "text",
                "why": "Key",
            },
            {
                "table": "song_languages",
                "name": "language",
                "type": "text",
                "why": "It",
            },
        ],
    }
}
FIELD = {"name": "language", "type": "str", "proposed": "song_languages.language"}


def _piece(path: str, *lines: str, module: str | None = None) -> Piece:
    return Piece(ref=f"r:{path}", path=path, start_line=1, lines=lines, module=module)


def test_database_structure_with_no_database_or_data_model_is_refused() -> None:
    assert structure_problems(framed(LANGUAGES, FIELD), Known()) == [NO_DATABASE]
    assert "a new input or computed field on the record" in NO_DATABASE


def test_a_connected_database_or_a_data_model_allows_it() -> None:
    assert structure_problems(framed(LANGUAGES, FIELD), TABLES) == []
    assert structure_problems(framed(LANGUAGES, FIELD), Known(data_model=True)) == []


def test_planning_structure_is_unaffected() -> None:
    proposed = {
        "planning": {
            "line_items": [
                {
                    "module": "Payout",
                    "name": "Quota",
                    "format": "number",
                    "why": "Quota",
                }
            ]
        }
    }
    assert NO_DATABASE not in structure_problems(framed(proposed), PLAN)


@pytest.mark.parametrize(
    "piece",
    [
        _piece("app/models.py", "class Deal(Base):", "    __tablename__ = 'deal'"),
        _piece("app/models/deal.py", "class Deal:", "    pass"),
        _piece("db/migrations/0003_region.py", "def upgrade():", "    pass"),
        _piece("schema/001.sql", "-- the deals"),
        _piece(
            "app/repo.py", "def rows(c):", "    return c.execute('SELECT id FROM deal')"
        ),
        _piece(
            "app/doc.py", "def get(name):", "    return api.db.get_value('Deal', name)"
        ),
        _piece("app/orm.py", "region = mapped_column(String)"),
    ],
    ids=lambda p: p.path,
)
def test_a_slice_with_a_data_model_or_a_database_read_counts(piece: Piece) -> None:
    assert data_model([piece])


@pytest.mark.parametrize(
    "piece",
    [
        _piece(
            "lyrics/lyrics.py",
            "def pick(results):",
            '    """Select the best from them."""',
        ),
        _piece("lyrics/settings.py", "RESULTS_PER_PAGE = 10"),
        _piece("Payout / Rate", "SELECT FROM x TABLE", module="Payout"),  # a line item
    ],
    ids=lambda p: p.path,
)
def test_plain_code_words_and_planning_formulas_dont_count(piece: Piece) -> None:
    assert not data_model([piece])


def test_the_frame_check_reads_the_slices_sent() -> None:
    proposed = framed(LANGUAGES, FIELD)
    assert NO_DATABASE in frame_problems(proposed, INPUTS)  # the world: plain code
    model = _piece("comp/models.py", "class Deal(Base):", "    region = Column(Text)")
    with_model = replace(SYSTEM, pieces=(SLICE, model))
    allowed = frame_problems(proposed, replace(INPUTS, systems=(with_model,)))
    assert NO_DATABASE not in allowed
