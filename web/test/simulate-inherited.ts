// CR-1061's simulation once it follows CR-1042's contract v2 (ADR 0015 §4),
// shaped as lib/api/schema.d.ts declares SimScenarioOut.inherited and
// CrSimulationOut.inherited_left_out: four signed scenarios run again (two the same, one changed and
// explained by D2 and the cap, one changed by a cent with nothing behind it) and two left out. And
// the stale snapshot (§3): CR-1058 closed since CR-1061 simulated. Money is "USD cents". Synthetic only.
import type { S } from "./fixtures";
import type { SimOut } from "./simulate1061";

export type InheritMode = "mixed" | "left-only";

const out = (net: number, disc: number) => ({ net_total_cents: net, discount_cents: disc });

type Case = [
  id: string,
  signedId: string,
  title: string,
  signed: [number, number],
  after: [number, number],
  explainedBy: string[] | null,
];
/** Each case: what CR-1042 v2 signed, what this change gives, and code's `explained_by` when it
 * changed (null when the same). */
const CASES: Case[] = [
  ["I-01", "S1", "Repeat customer, a $900 order", [85500, 4500], [85500, 4500], null],
  ["I-02", "S2", "First order, $1,200", [120000, 0], [120000, 0], null],
  [
    "I-03",
    "S3",
    "Repeat customer, a $12,000 order",
    [1140000, 60000],
    [1150000, 50000],
    ["D2", "loyalty_cap_cents"],
  ],
  ["I-04", "S7", "An invoice split across two lines", [47025, 2475], [47024, 2476], []],
];

function scenario([id, signedId, title, signed, , by]: Case): S["SimScenarioOut"] {
  const same = by === null;
  return {
    id,
    kind: "normal",
    title,
    provenance: "contract:CR-1042:v2",
    record: {
      id,
      customer: `C-1${id.slice(2)}`,
      earlier_paid: 2,
      total_cents: signed[0] + signed[1],
    },
    exercises: [],
    by: "inherited",
    in_combined: true,
    inherited: {
      cr: "CR-1042",
      version: 2,
      signed_id: signedId,
      expected: out(...signed),
      result: same ? "same" : "changed",
      explained_by: by ?? [],
    },
  };
}

function cells([id, , , signed, after]: Case): S["Cell"][] {
  return ["erp", "ana"].map((system) => ({
    scenario: id,
    system,
    agreement: "agreed",
    votes: 3,
    ran: 3,
    waits_for: [],
    as_is: out(...signed),
    to_be: out(...after),
    trace: { as_is: [], to_be: [] },
    dissent: [],
  }));
}

const LEFT_OUT: S["InheritedLeftOut"][] = [
  {
    cr: "CR-1042",
    version: 2,
    title: "Credit posted on the payout date",
    signed_id: "S9",
    reason: "schema_moved: credit_posted_on",
  },
  {
    cr: "CR-1042",
    version: 2,
    title: "A credit note with no order",
    signed_id: "S10",
    reason: "outputs_gone",
  },
];

/** The baseline the cases came from, per system (`CrSimulationOut.baselines`). */
const BASELINES: S["SimBaselineOut"][] = [
  {
    cr: "CR-1042",
    version: 2,
    title: "Loyalty discount on repeat orders",
    system: "erp",
    system_label: "ERPNext",
    signed_by: ["Finance", "Sales Operations"],
    closed_at: "2026-11-13T09:00:00Z",
  },
];

/** The simulation with CR-1042 v2's cases at the end, as code adds them; `left-only` keeps none of
 * them, only the cases left out. A running row keeps them too, so only the page's own guard hides
 * them while PROTOLAB runs. */
export function withInherited(sim: SimOut, mode: InheritMode | undefined): SimOut {
  if (!mode) return sim;
  const kept = mode === "mixed" ? CASES : [];
  return {
    ...sim,
    scenarios: [...sim.scenarios, ...kept.map(scenario)],
    cells: [...sim.cells, ...kept.flatMap(cells)],
    inherited_left_out: LEFT_OUT,
    baselines: BASELINES,
  };
}

/** CR-1058 closed after CR-1061's snapshot. */
export const STALE: S["Baseline"][] = [
  {
    cr: "CR-1058",
    version: 1,
    title: "Count partner-sourced orders at half credit",
    closed_at: "2026-11-15T14:52:00Z",
  },
];

export const STALE_TEXT =
  "CR-1058 was approved since you simulated; Run again to include its cases";
