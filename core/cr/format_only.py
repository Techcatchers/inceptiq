"""Today's figures as Simulate shows them beside a rounded after:
0.7.0 rounds a decimal output's to-be by its rule and keeps today's real
figure, so Safety Stock Days read 2.5516… today against 2.55 after, a change that is
only the after's rounding. When today's figure, rounded by the same rule, is the after
figure, the API shows today at that precision too, and the scenario reads unchanged; a
real difference (22.75 today, 22.7 after, from 22.749) keeps today's exact figure. The
stored cells never change: this is the view's. Pure.
"""

from collections.abc import Sequence

from core.agents.protolab import rounding
from core.agents.protolab.schemas import Cell, Frame


def aligned(cells: Sequence[Cell], frame: Frame | None) -> list[Cell]:
    """``cells`` with each format-only today figure written as its after is."""
    rules = (
        rounding.rules(frame, {p.name: p.value for p in frame.params}) if frame else {}
    )
    ruled = {name: rule for name, rule in rules.items() if rule is not None}
    if not ruled:
        return list(cells)
    out: list[Cell] = []
    for c in cells:
        today, after = c.as_is, c.to_be
        if today is None or after is None:
            out.append(c)
            continue
        shown = dict(today)
        for name, rule in ruled.items():
            if name in today and name in after:
                same = rounding.rounded(today[name], rule)
                if same is not None and same == after[name] and same != today[name]:
                    shown[name] = same
        out.append(c if shown == today else c.model_copy(update={"as_is": shown}))
    return out
