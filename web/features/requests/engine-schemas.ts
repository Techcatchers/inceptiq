// The payout engine's shapes, as the Simulate tab reads them (ADR 0004 §6–7): a project's examples
// with their readings, stateless runs under changed rules, and the CR's behaviour. Every figure is the
// engine's: cents, basis points and the steps of "how it's computed".
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

export const Rules = declared<Schemas["Rules"]>()(
  z.object({
    policy_by: z.enum(["booking", "close"]),
    amount: z.enum(["original", "amended"]),
    credits: z.enum(["none", "applied", "applied_and_tagged"]),
    threshold: z.enum(["none", "accelerator", "cap"]),
    threshold_bp: z.number().default(10_000),
    multiplier_bp: z.number().default(15_000),
  }),
);
export type Rules = z.infer<typeof Rules>;

export const Step = z.object({
  name: z.enum(["policy", "amount", "basis", "commission", "threshold", "flag"]),
  cents: z.number().nullish(),
  bp: z.number().nullish(),
  /** The threshold step's money: + what the accelerator adds, − what the cap holds back. */
  effect_cents: z.number().nullish(),
  refs: z.array(z.string()).default([]),
});
export type Step = z.infer<typeof Step>;

export const Payout = declared<Schemas["Payout"]>()(
  z.object({
    policy_version: z.string(),
    basis_cents: z.number(),
    rate_bp: z.number(),
    payout_cents: z.number(),
    steps: z.array(Step),
    flags: z.array(z.enum(["credits_exceed_amount", "amended_after_close", "credit_after_payout"])),
    /** What credits posted after the payout would have taken off: flagged, never clawed back. */
    variance_cents: z.number(),
  }),
);
export type Payout = z.infer<typeof Payout>;

const Deal = z.object({
  id: z.string(),
  rep_id: z.string(),
  booked_on: z.string(),
  closed_on: z.string(),
  amount_cents: z.number(),
  amended_on: z.string().nullish(),
  amended_amount_cents: z.number().nullish(),
  credits: z
    .array(z.object({ id: z.string(), amount_cents: z.number(), kind: z.string() }))
    .default([]),
});

export const Example = declared<Schemas["ExampleOut"]>()(
  z.object({
    id: z.string(),
    kind: z.enum(["normal", "boundary", "exception"]),
    title: z.string(),
    inputs: z.object({
      deal: Deal,
      rep_quarter: z
        .object({ quota_cents: z.number(), attained_before_cents: z.number() })
        .nullish(),
    }),
    readings: z.array(
      z.object({
        id: z.string(),
        title: z.string(),
        note: z.string().nullable(),
        rules: Rules,
        payout: Payout,
        /** What the systems pay today (D for CR-1042). */
        as_is: z.boolean(),
        /** This payout less the as-is reading's on the same example, from the engine. */
        delta_cents: z.number().nullable(),
      }),
    ),
    exercises: z.array(z.string()),
    today: z.object({ payout_cents: z.number(), source: z.string(), at: z.string() }).nullable(),
    source: z.string(),
    computed_at: z.string(),
  }),
);
export type Example = z.infer<typeof Example>;
export type Reading = Example["readings"][number];

export const Simulation = declared<Schemas["SimulationOut"]>()(
  z.object({
    results: z.array(z.object({ example_id: z.string(), rules: Rules, payout: Payout })),
    at: z.string(),
  }),
);
export type Simulation = z.infer<typeof Simulation>;

const PersonRef = z.object({ id: z.string(), display_name: z.string() });

export const Behaviour = declared<Schemas["BehaviourOut"]>()(
  z.object({
    fingerprint: z.string(),
    statement: z.string().nullable(),
    rules: Rules,
    example_id: z.string(),
    /** Null while `unpriced` names anything: no figure on a guess. */
    payout: Payout.nullable(),
    /** Labels of decisions answered in the person's own words: they set no engine rule. */
    unpriced: z.array(z.string()),
    /** The hero's reading that pays exactly what the behaviour does: marked "Approved". */
    reading_id: z.string().nullable(),
    decisions: z.array(
      z.object({
        label: z.string(),
        key: z.string(),
        decision: z.object({
          id: z.string(),
          value: z.string(),
          by: PersonRef.nullable(),
          at: z.string(),
          reused_from: z.string().nullable(),
          /** The department a stated decision still waits on (ADR 0014); null once decided. */
          awaiting: z.object({ id: z.string(), name: z.string() }).nullable(),
        }),
      }),
    ),
    approval: z.object({ by: PersonRef, at: z.string(), fingerprint: z.string() }).nullable(),
  }),
);
export type Behaviour = z.infer<typeof Behaviour>;

/** Finance's card (ADR 0008 §2, get_cr_expense): the behaviour against the Forecast reading on the
 * project's normal examples. The engine's sums in cents; a null total means a line has no figure. */
export const Expense = declared<Schemas["ExpenseOut"]>()(
  z.object({
    fingerprint: z.string(),
    baseline: z.literal("forecast"),
    today_rules: Rules,
    behaviour_rules: Rules,
    lines: z.array(
      z.object({
        example_id: z.string(),
        title: z.string(),
        today: Payout,
        /** Null when the engine refuses the behaviour on this example; `error` says why. */
        behaviour: Payout.nullable(),
        error: z.string().nullable(),
        delta_cents: z.number().nullable(),
      }),
    ),
    today_cents: z.number(),
    behaviour_cents: z.number().nullable(),
    delta_cents: z.number().nullable(),
    computed_at: z.string(),
  }),
);
export type Expense = z.infer<typeof Expense>;
