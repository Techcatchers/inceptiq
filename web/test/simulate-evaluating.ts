// ADR 0012 §12.15: CR-1061's two-run row while the evaluator scores. Both runs finished, so the API
// sends their results with code's provisional picks (the no-evaluation outcome, `noeval`), `state`
// still `running` and `phase: "evaluating"`; `held` and `evaluation` null, nothing asked. S1's plan
// cell agrees within tolerance but not exactly (a `dissent`), so it's provisional too.
import type { SimOut } from "./simulate1061";

export function evaluating(sim: SimOut): SimOut {
  // The second system of a scenario both systems agree on (S1: ERPNext first, exactly, then the
  // plan, within tolerance), so the scenario's worst cell is the exact one.
  const close = sim.cells.findIndex(
    (c) => c.agreement === "agree" && c.system === "ana" && c.scenario === "S1",
  );
  const cells = sim.cells.map((c, i) =>
    i === close
      ? { ...c, dissent: [{ run: c.picked === 1 ? 2 : 1, as_is: c.as_is, to_be: c.to_be }] }
      : c,
  );
  return {
    ...sim,
    state: "running",
    phase: "evaluating",
    held: null,
    evaluation: null,
    asked: [],
    cells,
    picks: sim.picks.map((p) => ({ ...p, question: null })),
  };
}

/** The finish: the same row, closed ok with the evaluator's picks (here, the scored `ok` mode). */
export const finished = (sim: SimOut): SimOut => ({ ...sim, phase: "done" });
