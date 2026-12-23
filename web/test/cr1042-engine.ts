// CR-1042's engine figures, generated from synthetic/cr1042.py's seed by the real engine
// (core.engine.payout.compute, via core.cr.simulate.example_out): the examples as list_examples serves
// them, and the payout for every run the web's tests make. The web never computes a figure, and
// neither do its mocks. Regenerate cr1042-engine.json when the seed or the engine changes
// (a script over core.engine and synthetic.cr1042).
// cr1042-followups.json (ADR 0008) adds EX-2, S9's credit posted after the payout, and Finance's
// expense lines (Forecast, reading A, against the behaviour).
import type { components } from "../lib/api/schema";
import data from "./cr1042-engine.json" with { type: "json" };
import more from "./cr1042-followups.json" with { type: "json" };

type S = components["schemas"];

export const BEHAVIOUR_RULES = data.behaviour as S["Rules"];
export const VARIANTS = data.variants as Record<string, S["Rules"]>;
export const EXAMPLES = [...data.examples, ...more.examples] as S["ExampleOut"][];
/** The engine's payout for each example under each of VARIANTS. */
export const RUNS = { ...data.runs, ...more.runs } as Record<string, Record<string, S["Payout"]>>;
/** get_cr_expense's engine part: the lines and their sums. */
export const EXPENSE = more.expense as Pick<
  S["ExpenseOut"],
  "today_rules" | "lines" | "today_cents" | "behaviour_cents" | "delta_cents"
>;

/** Approve's 409 on a seeded CR since LOGIQ 0.10.0 (core/cr/approval.py `RETIRED`). */
export const RETIRED =
  "This project's examples aren't priced any more; approve from PROTOLAB's simulation";
