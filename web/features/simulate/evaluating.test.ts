// ADR 0012 §12.15's web rules: the phase, which cells the evaluator is choosing, and what a read
// with no phase (an older server) means.
import { describe, expect, it } from "vitest";
import { simulation, simWorld } from "@/test/simulate-api";
import { phaseOf } from "./helpers";
import { choosing, isEvaluating, provisionalAgree } from "./evaluating";
import { CrSimulation } from "./schemas";
import { twoHeadline, twoTally } from "./two-runs";

const read = (over: Parameters<typeof simWorld>[0]) =>
  CrSimulation.parse(simulation(simWorld({ twoRun: "ok", ...over })));

describe("while the evaluator scores", () => {
  it("is still running, with its own results on show", () => {
    const sim = read({ evaluating: Infinity });
    expect(sim.state).toBe("running");
    expect(isEvaluating(sim)).toBe(true);
    expect(phaseOf({ sim, lastOk: null, queued: null })).toEqual({
      running: true,
      failed: false,
      shown: sim,
      unheld: false,
    });
  });

  it("parses a read with no phase, as an older server sends, as not evaluating", () => {
    const old: Record<string, unknown> = {
      ...simulation(simWorld({ twoRun: "ok", evaluating: Infinity })),
    };
    delete old.phase;
    const sim = CrSimulation.parse(old);
    expect(isEvaluating(sim)).toBe(false);
    expect(phaseOf({ sim, lastOk: null, queued: null }).shown).toBeNull();
  });

  it("chooses every differing cell, close call or not, and marks a near-agreement", () => {
    const sim = read({ evaluating: Infinity });
    const marks = new Set(sim.cells.filter((c) => choosing(sim, c)).map((c) => c.two));
    expect([...marks].sort()).toEqual(["close_call"]);
    expect(sim.cells.filter((c) => provisionalAgree(sim, c))).toHaveLength(1);
    // A finished row marks nothing.
    const done = read({ evaluated: true });
    expect(done.cells.some((c) => choosing(done, c) || provisionalAgree(done, c))).toBe(false);
  });

  it("words the summary and its tally as the evaluator's, never close calls", () => {
    const sim = read({ evaluating: Infinity });
    expect(twoHeadline(sim)).toBe(
      "Two runs · agree on 15 of 18 results · the evaluator is choosing which run to use",
    );
    expect(twoTally(sim).map((t) => t.label)).toEqual(["15 agree", "3 the evaluator is choosing"]);
  });
});
