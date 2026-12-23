// Two runs' read models on Simulate (ADR 0012 §12.9, §12.12; core/cr/pick_schemas.py): each system's
// pick, the evaluator's scores in run terms, the headline's counts and each run's code gates, tied to
// the generated types (`declared`). Every value is code's; the web shows them and computes none. Runs
// are 1-based, as `runs[].n`; empty or null on k = 3 rows.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

export const SECTIONS = ["logic", "params", "edge_cases", "explanation", "draft"] as const;
export type Section = (typeof SECTIONS)[number];
const SectionEnum = z.enum(SECTIONS);
const RunPick = z.enum(["1", "2", "both", "tie"]);
/** A figure per run, by its number ("1", "2"): read with `byRun`. */
const RunScores = z.record(z.string(), z.number());

export const Pick = declared<Schemas["PickOut"]>()(
  z.object({
    system: z.string(),
    /** 1 or 2; null while a close call is open. */
    run: z.number().nullable(),
    verdict: z.enum(["single", "agree", "clear", "close_call"]),
    by: z.enum(["evaluator", "code", "answer", "single"]),
    /** Logic, params and edge cases: the mean of the two orders, 0 to 12. */
    substance: RunScores.nullable(),
    /** The substance's most (logic, params and edge cases at 4 each). */
    substance_max: z.number(),
    total: RunScores.nullable(),
    higher_on: z.array(SectionEnum),
    reasons: z.array(z.object({ text: z.string(), scenarios: z.array(z.string()) })),
    question: z
      .object({
        id: z.string(),
        label: z.string(),
        /** The question LOGIQ asked, as asked. */
        text: z.string(),
        state: z.enum(["open", "answered"]),
        answer_run: z.number().nullable(),
      })
      .nullable(),
    /** On an open close call: the run the flow, the lines and the code follow for now. */
    provisional_run: z.number().nullable(),
    left_out: z.boolean(),
    /** Who answered the close call ("Mei Tanaka chose · D3"); null unless `by` is answer. */
    answered_by: z.object({ id: z.string(), display_name: z.string() }).nullable(),
  }),
);
export type Pick = z.infer<typeof Pick>;

const Side = z.object({
  mean: z.number(),
  scores: z.array(z.number()),
  reasons: z.array(z.string()),
  scenarios: z.array(z.string()),
});

const EvalSection = z.object({
  section: SectionEnum,
  pick: RunPick,
  order_flip: z.boolean(),
  runs: z.record(z.string(), Side),
});
export type EvalSection = z.infer<typeof EvalSection>;

export const Evaluation = declared<Schemas["EvaluationOut"]>()(
  z.object({
    state: z.enum(["ok", "one_order", "failed"]),
    failed: z.enum(["schema_invalid", "provider_error"]).nullable(),
    overall: z
      .object({ pick: RunPick, total: RunScores, max: z.number(), reasons: z.array(z.string()) })
      .nullable(),
    systems: z.array(z.object({ system: z.string(), sections: z.array(EvalSection) })),
    coverage: z.array(
      z.object({
        scenario: z.string(),
        verdict: z.enum(["keep", "duplicate"]),
        of: z.string().nullable(),
        reasons: z.array(z.string()),
        in_combined: z.boolean(),
      }),
    ),
  }),
);
export type Evaluation = z.infer<typeof Evaluation>;

export const MatrixCounts = declared<Schemas["MatrixCountsOut"]>()(
  z.object({
    cells: z.number(),
    agree: z.number(),
    differ: z.number(),
    close_call: z.number(),
    single: z.number(),
    close_call_systems: z.number(),
    single_systems: z.array(z.string()),
  }),
);
export type MatrixCounts = z.infer<typeof MatrixCounts>;

/** One run's system: its code gates (code's fixed line when one failed) and that run's own work,
 * its lines, cites and the params it read; empty when its logic never came back. */
export const RunSystem = (line: z.ZodType<Schemas["Line"]>) =>
  z.object({
    system: z.string(),
    ok: z.boolean(),
    checks: z.array(z.object({ check: z.string(), ok: z.boolean(), detail: z.string() })),
    today: z.array(line).default([]),
    after: z.array(line).default([]),
    cites: z.array(z.object({ ref: z.string(), lines: z.array(z.number()) })).default([]),
    params_read: z.array(z.object({ name: z.string(), used: z.boolean() })).default([]),
  });
export type RunSystem = z.infer<ReturnType<typeof RunSystem>>;

/** A run's value in a by-run record (`{"1": 11.5, "2": 7}`), by its 1-based number. */
export const byRun = <T>(values: Record<string, T> | null | undefined, n: number): T | undefined =>
  values?.[String(n)];
