"""CR-1061's eval case offline: the code-only set loads with no data model and no
database, ``db-schema-needed`` now sends one (so its proposed column still stands),
and ``no_database_proposed`` and ``runs_all_ok`` score a simulation by code. No model
or sandbox is called."""

from dataclasses import replace

import pytest

from core.agents.protolab.accept import known
from core.agents.protolab.structure import Proposed
from evals.protolab import cases, metrics
from evals.protolab.cases import Case, Expect
from evals.tests.test_protolab_metrics import simulated

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_the_code_only_case_sends_no_database_and_no_data_model() -> None:
    set_id, (case,) = cases.load(cases.CODE_ONLY)
    assert (set_id, case.id, case.expect.no_database) == (
        "protolab_code_only",
        "code-only-lyrics-ranking",
        True,
    )
    sent = known(case.read.inputs)
    assert not sent.tables
    assert not sent.data_model
    schema = next(c for c in cases.load(cases.DEV)[1] if c.id == "db-schema-needed")
    assert known(schema.read.inputs).data_model  # its data_model flag


async def test_proposing_no_table_and_every_run_ok_meet_the_gates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await simulated(monkeypatch)
    _, (lyrics,) = cases.load(cases.CODE_ONLY)
    case = Case(lyrics.id, lyrics.read, Expect(no_database=True))
    scores = metrics.score(case, done)
    assert (scores["no_database_proposed"], scores["runs_all_ok"]) == (1.0, 1.0)
    assert done.frame is not None
    table = {"tables": [{"name": "song_languages", "why": "Languages"}]}
    proposing = done.frame.model_copy(
        update={"proposed": Proposed.model_validate({"database": table})}
    )
    scored = metrics.score(case, replace(done, frame=proposing))
    assert scored["no_database_proposed"] == 0.0
