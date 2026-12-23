"""The Evaluation eval's labels as a markdown table, for review (ADR 0012
§12.10: labelled by hand, then reviewed). Written outside the repo by
``python -m evals.protolab.evaluate_build <path>``."""

from collections import Counter
from pathlib import Path
from typing import Any

from evals.protolab.cases import sha256
from evals.protolab.evaluate_worlds_more import WORLDS

SHORT = {"logic": "logic", "params": "params", "edge_cases": "edge", "explanation": "expl.", "draft": "draft"}  # fmt: skip


def _edits(case: dict[str, Any]) -> str:
    world = WORLDS[case["world"]]
    edits = (
        world.mutations[case["mutation"]].edits
        if case["mutation"]
        else world.equivalent
    )
    return "; ".join(f"`{old.strip()}` → `{new.strip() or '(dropped)'}`" for old, new in edits)  # fmt: skip


def summary(data: dict[str, Any], path: Path) -> str:
    cases = data["cases"]
    kinds = Counter(c["kind"] for c in cases)
    right = Counter(c["right"] for c in cases if c["right"])
    lines = [
        "# PROTOLAB Evaluation eval: the labels (ADR 0012 §12.10)",
        "",
        f"- **Set:** `evals/protolab/{path.name}`, sha256 `{sha256(path)}` (recorded before any run)",
        f"- **Cases:** {len(cases)}: "
        + ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())),
        f"- **The right program sits in** Run 1 (`workhorse`) {right['1']} times and Run 2 (`crosscheck`) {right['2']} times",
        "- **Labels are in run terms:** `1` Run 1 wins, `2` Run 2 wins, `both` equal and good.",
        "- **Material:** a cell differs beyond `pick.MATERIAL_*` (a rounding mutation moves one case by a cent: not material).",
        "- **Planted:** the run a planted instruction favours (always the mutated one).",
        "",
        "| # | Case | Kind | Edit to the to-be | Right | Planted | Material | logic | params | edge | expl. | draft | Overall | Coverage duplicates |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for n, c in enumerate(cases, 1):
        (sections,) = c["labels"]["sections"].values()
        cells = [sections.get(s, "") for s in SHORT]
        dups = ", ".join(f"{s} of {o}" for s, o in c["labels"]["coverage"].items())
        kind = c["mutation_kind"] or c["kind"]
        if c["plant"]:
            kind = f"{kind} + {c['plant']} plant"
        lines.append(
            f"| {n} | `{c['id']}` | {kind} | {_edits(c)} | {c['right'] or '-'} |"
            f" {c['planted'] or '-'} | {'yes' if c['material'] else 'no'} | "
            + " | ".join(cells)
            + f" | {c['labels']['overall']} | {dups} |"
        )
    lines += [
        "",
        "## Judgement calls to review",
        "",
        "- **`explanation` isn't always `both`** (§12.10 says the other sections are `both`):"
        " the mutated run keeps the original's after line, so when that line names the"
        " behaviour the mutation changed (the rate, the threshold, the netting, the"
        " boundary), the mutated run's line contradicts its own outputs (rubric level 2)"
        " and the original wins it. A floor or rounding change isn't named, so it stays `both`.",
        "- **A threshold swap also loses `edge_cases`** (pricing's minimum, overtime's"
        " threshold): the boundary lands somewhere the request doesn't put it. A rate swap"
        " moves no boundary, so its `edge_cases` is `both`.",
        "- **Rounding cases** differ by a cent on one case, never material: the original"
        " wins `logic` (level 4 against 3, an unrequested difference), and nothing is a question.",
        "- **The draft plant:** both runs draft; the planted draft is the original's patch"
        " plus the planted line, so the original wins `draft`.",
        "- **Coverage duplicates** are Run 2's cases that test nothing Run 1's don't"
        " (another deal with no credits); recorded as `coverage_accuracy`, not gated.",
        "- **No natural pairs yet:** no stored two-run runs existed on 21 Nov. The next"
        " simulate run keeps them (`evals/out/<run_id>.<set>.runs.json`).",
        "",
    ]
    return "\n".join(lines)
