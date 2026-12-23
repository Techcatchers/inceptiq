// CR-1061's contract once ADR 0015 is in play (the change-this design, screens 16 to 21),
// shaped as lib/api/schema.d.ts declares ContractOut.inherits, replaced_by, stale_baselines and
// Signer.reason: `follows` changes CR-1042's contract v2 on ERPNext (I-03 explained, I-04 not, two
// the same, two left out), and Finance and Sales Operations signed v2; `same` changes nothing CR-1042
// signed; `alone` follows a v2 its requester approved alone; `held` is in sign-off while CR-1058,
// closed since the snapshot, holds the close (`staleOnly`: stale, with no hold item yet); `replaced` is signed, and CR-1072's close replaced
// ERPNext. Synthetic only.
import type { S } from "./fixtures";
import { STALE } from "./simulate-inherited";

export type Memory = "follows" | "same" | "alone" | "held" | "staleOnly" | "replaced";

const REASON = "Signed CR-1042's contract v2, which changes on I-03 and I-04";
const CHANGED = [
  { id: "I-03", was: "S3" },
  { id: "I-04", was: "S7" },
];
const TITLE = "Loyalty discount on repeat orders";
const CLOSED_AT = "2026-11-18T09:00:00Z";

type Case = [id: string, signed: string, result: "same" | "changed", by: string[], title: string];
const CASES: Case[] = [
  ["I-01", "S1", "same", [], "Repeat customer, a $900 order"],
  ["I-02", "S2", "same", [], "First order, $1,200"],
  ["I-03", "S3", "changed", ["D2", "loyalty_cap_cents"], "Repeat customer, a $12,000 order"],
  ["I-04", "S7", "changed", [], "An invoice split across two lines"],
];
const SIGNED: Record<string, [number, number]> = {
  "I-01": [85500, 4500],
  "I-02": [120000, 0],
  "I-03": [1140000, 60000],
  "I-04": [47025, 2475],
};
const NOW: Record<string, [number, number]> = {
  ...SIGNED,
  "I-03": [1150000, 50000],
  "I-04": [47024, 2476],
};

const out = ([net, disc]: [number, number]) => ({ net_total_cents: net, discount_cents: disc });

function inherits(m: Memory): S["InheritsOut"][] {
  if (m !== "follows" && m !== "same" && m !== "alone") return [];
  return [
    {
      cr: "CR-1042",
      version: 2,
      system: "erp",
      label: "ERPNext",
      title: TITLE,
      closed_at: CLOSED_AT,
      approved_alone: m === "alone",
      scenarios: CASES.map(([id, signed, result, by, title]) => ({
        id,
        signed_id: signed,
        title,
        expected: out(SIGNED[id] ?? [0, 0]),
        result: m === "same" ? "same" : result,
        explained_by: m === "same" ? [] : by,
      })),
      left_out: [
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
      ],
    },
  ];
}

/** Finance and Sales Operations signed CR-1042 v2, so they carry why (core/cr/contract_view `_why`). */
const withReasons = (signers: S["Signer"][]): S["Signer"][] =>
  signers.map((s) =>
    s.department && ["Finance", "Sales Operations"].includes(s.department.name)
      ? { ...s, reason: REASON, changed: CHANGED }
      : s,
  );

const SOFIA = { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" };

/** The contract with the world's ADR 0015 state on it. */
export function withMemory(m: Memory | undefined, c: S["ContractOut"]): S["ContractOut"] {
  if (!m) return c;
  const follows = m === "follows";
  const cases = inherits(m).length ? CASES : [];
  const memo = {
    ...c,
    outcomes: [
      ...c.outcomes,
      ...cases.map(([id]) => ({ scenario: id, outputs: out(NOW[id] ?? [0, 0]) })),
    ],
    signers: follows ? withReasons(c.signers) : c.signers,
    inherits: inherits(m),
  };
  // A stale snapshot with no hold item yet (before its `waiting_on` item lands): no hold card.
  if (m === "staleOnly") return { ...memo, stale_baselines: STALE };
  if (m === "held")
    return {
      ...memo,
      stale_baselines: STALE,
      waiting_on: [
        {
          label: "CR-1058 was approved since you simulated; Run again to include its cases",
          department: null,
          person: null,
          people: [SOFIA],
        },
        ...c.waiting_on,
      ],
    };
  if (m === "replaced") {
    const at = "2026-11-15T15:50:00Z";
    return {
      ...memo,
      replaced_by: [{ system: "erp", cr: "CR-1072", version: 1, at }],
      conformance: c.conformance && {
        ...c.conformance,
        cells: c.conformance.cells.map((x) =>
          x.system === "erp" ? { ...x, status: "not_run", reason: "replaced", breaks: [] } : x,
        ),
      },
    };
  }
  return memo;
}

/** The pinned simulation with the signed cases on it: what CR-1042 v2 signed for each. */
export function withMemorySim(
  { memory: m, canRerun }: { memory?: Memory; canRerun?: boolean },
  sim: S["CrSimulationOut"],
): S["CrSimulationOut"] {
  // The owner may run it again only where a world says so (Run again in sign-off, ADR 0015 §3).
  const rerun = canRerun ? { can_rerun: true } : {};
  if (!inherits(m ?? "held").length) return { ...sim, ...rerun };
  return {
    ...sim,
    scenarios: [
      ...sim.scenarios,
      ...CASES.map(([id, signed, result, by, title]) => ({
        id,
        kind: "normal" as const,
        title,
        provenance: "contract:CR-1042:v2",
        record: null,
        exercises: [],
        by: "inherited" as const,
        in_combined: true,
        inherited: {
          cr: "CR-1042",
          version: 2,
          signed_id: signed,
          expected: out(SIGNED[id] ?? [0, 0]),
          result,
          explained_by: by,
        },
      })),
    ],
  };
}
