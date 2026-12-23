// The CR-1042 world's engine routes, for test/cr-api.ts: list_examples and run_simulation, answered
// from the real engine's generated table (cr1042-engine.ts). A run the table doesn't hold is a test
// bug, so it answers 422 rather than inventing a figure.
import { at, EXAMPLES } from "./cr1042";
import { RUNS, VARIANTS } from "./cr1042-engine";
import type { S } from "./fixtures";

export interface EngineWorld {
  /** Answer run_simulation with a 503. */
  failSimulation?: boolean;
  /** Every run_simulation body, for tests to check what was asked. */
  simulations: S["SimulationIn"][];
  /** A plugin has read what the system of record pays today for DL-4520. */
  todayRead?: boolean;
}

type Reply = { status: number; body?: unknown };

const same = (a: S["Rules"], b: S["Rules"]) =>
  (Object.keys(b) as (keyof S["Rules"])[]).every((k) => a[k] === b[k]);

function engine(exampleId: string, rules: S["Rules"]): S["Payout"] | undefined {
  const variant = Object.entries(VARIANTS).find(([, r]) => same(rules, r))?.[0];
  return variant ? RUNS[exampleId]?.[variant] : undefined;
}

export const examples = (w: EngineWorld): S["ExampleOut"][] =>
  EXAMPLES.map((e) =>
    w.todayRead && e.id === "DL-4520"
      ? { ...e, today: { payout_cents: 2_400_000, source: "the comp model", at: at("10:30") } }
      : e,
  );

export function simulate(w: EngineWorld, body: S["SimulationIn"]): Reply {
  w.simulations.push(body);
  if (w.failSimulation)
    return { status: 503, body: { detail: "The comp model export timed out." } };
  const results = body.runs.map((r) => ({
    example_id: r.example_id,
    rules: r.rules,
    payout: engine(r.example_id, r.rules),
  }));
  if (results.some((r) => !r.payout))
    return { status: 422, body: { detail: "No engine run in the fixture for these rules." } };
  return { status: 200, body: { results, at: "2026-11-13T10:42:18Z" } };
}
