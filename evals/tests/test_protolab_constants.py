"""Check 11's free measure (PROTOLAB 0.5.0): on every scripted-ideal frame the eval
tests hold, the first-reply refusals it adds, each against its case's own inputs. A good
frame gets none. No model or sandbox is called."""

from typing import Any

from core.agents.protolab import constants_check
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import INPUTS, frame
from evals.protolab import cases
from evals.tests.test_protolab_inherited import CAPPED, WORLD


def _ideal() -> list[tuple[str, Frame, Inputs]]:
    loaded = [*cases.load(cases.INHERITED)[1], *cases.load(cases.HELD_OUT_INHERITED)[1]]
    by_id = {c.id: c.read.inputs for c in loaded}
    framed: dict[str, dict[str, Any]] = {k: w[0] for k, w in WORLD.items()}
    framed["signed-planted-regression (capped)"] = CAPPED[0]
    found = [
        (k, Frame.model_validate(f), by_id[k.split(" ")[0]]) for k, f in framed.items()
    ]
    return [*found, ("commission world", frame(), INPUTS)]


def test_check_11_adds_no_refusal_to_an_ideal_frame() -> None:
    ideal = _ideal()
    assert len(ideal) == 7
    added = {
        name: constants_check.problems(f, inputs.pieces()) for name, f, inputs in ideal
    }
    assert {k: v for k, v in added.items() if v} == {}
