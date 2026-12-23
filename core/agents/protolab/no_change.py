"""A request that changes nothing yet (PROTOLAB 0.7.1):
"Only analyze what would be impacted; don't change anything yet." The frame says so
in ``no_change``, citing the decision in force or the request's words that say it,
as a param cites its source; code checks the citation (``problems``, with the frame's
one retry) and then holds every run to it (``applied``): no draft, and no change
needed, so no model can propose a change the request ruled out. The to-be still shows
the what-if, which is what the simulation measures. Pure: no model, no sandbox.
"""

from core.agents.protolab.figures import Sources
from core.agents.protolab.params import FromDecision, FromRequest
from core.agents.protolab.schemas import Frame, Logic


def _squash(text: str) -> str:
    return " ".join(text.split()).casefold()


def problems(frame: Frame, sources: Sources) -> list[str]:
    """``no_change`` cites a decision that was sent, or the request's own words."""
    match frame.no_change:
        case FromDecision(decision=label) if label not in sources.decisions:
            return [
                f"no_change cites decision {label}, which wasn't sent: cite the decision"
                " that says to change nothing, or quote the request"
            ]
        case FromRequest(request=quote) if _squash(quote) not in _squash(
            sources.request
        ):
            return ["no_change's request quote isn't the request's words: quote them"]
        case _:
            return []


def applied(logic: Logic, frame: Frame) -> Logic:
    """``logic`` on a frame that changes nothing: its draft dropped and no change
    needed. Unchanged otherwise."""
    if frame.no_change is None:
        return logic
    change = logic.change.model_copy(update={"needed": False})
    return logic.model_copy(update={"draft": None, "change": change})
