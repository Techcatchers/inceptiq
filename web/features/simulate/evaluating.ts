// While the evaluator scores (ADR 0012 §12.15): both runs finished, so the view is their results
// with code's provisional picks, and the API's `phase` says so. Nothing here decides a pick: it only
// says which marks are provisional until the evaluator's results are in.
import type { Cell, CrSimulation } from "./schemas";

/** Both runs finished and the evaluator is choosing which run to use. */
export const isEvaluating = (sim: CrSimulation) => sim.phase === "evaluating";

/** The words every provisional block carries. */
export const PROVISIONAL = "the evaluator is choosing which run to use";

/** A cell the evaluator settles: the runs differ there (a close call or a difference code picked
 * provisionally), so both runs' figures show and no single After. */
export const choosing = (sim: CrSimulation, cell: Cell) =>
  isEvaluating(sim) && (cell.two === "close_call" || cell.two === "differ");

/** An agree cell whose two figures aren't identical (within §12.7's tolerance): the final pick can
 * choose the other run's figure, so it's provisional too. */
export const provisionalAgree = (sim: CrSimulation, cell: Cell) =>
  isEvaluating(sim) && cell.two === "agree" && (cell.dissent?.length ?? 0) > 0;
