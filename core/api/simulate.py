"""Simulate (ADR 0004 §6, §7): a project's examples with the readings each one carries,
and stateless engine runs for the threshold and multiplier what-ifs. Every figure is
the engine's; a reading it refuses is a 422.
"""

from datetime import UTC, datetime

from fastapi import APIRouter

from core.api.deps import CurrentProject, DbSession
from core.api.problems import INVALID, documented
from core.cr import simulate
from core.cr.simulate import ExampleOut, SimulationIn, SimulationOut
from core.db.repos import examples

router = APIRouter(prefix="/api", tags=["simulate"], responses=INVALID)


@router.get(
    "/projects/{project_id}/examples",
    operation_id="list_examples",
    responses=documented(404),
)
async def list_examples(
    project: CurrentProject, session: DbSession
) -> list[ExampleOut]:
    """The project's normal, boundary and exception examples, each with its readings
    computed by the engine."""
    rows = await examples.list_examples(session, project.id)
    today, at = simulate.as_is(rows), datetime.now(UTC)
    return [simulate.example_out(row, today, at) for row in rows]


@router.post(
    "/projects/{project_id}/simulations",
    operation_id="run_simulation",
    responses=documented(404),
)
async def run_simulation(
    body: SimulationIn, project: CurrentProject, session: DbSession
) -> SimulationOut:
    """Recompute examples under changed rules; nothing is stored. An unknown example, no
    policy in force, or a threshold rule with no quota is a 422."""
    rows = await examples.list_examples(session, project.id)
    results = simulate.run(rows, body.runs)
    return SimulationOut(results=results, at=datetime.now(UTC))
