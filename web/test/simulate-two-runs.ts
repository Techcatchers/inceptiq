// CR-1061's simulation as a two-run row (ADR 0012 §12):
// Run 1 `workhorse` and Run 2 `crosscheck`, a blind evaluator's scores, and code's picks.
// ERPNext is picked from Run 2 (`clear`, the runs differ on S7); IQ Revenue Plan is a close call,
// asked as D3 (S11 and R2-02); uat-db has no logic, so no pick. Run 2 wrote R2-01 to R2-03; R2-03
// repeats S1 and is out of Combined. Variants: Run 1 refused on ERPNext (`refused`), Run 2 failed
// everywhere (`one`), and the evaluator's scoring didn't come back (`noeval`, IQ Revenue Plan's D3
// and ERPNext's D4 asked), and D3 answered by Sofia Lindqvist for Run 2 (`answered`). Shaped as lib/api/schema.d.ts declares; runs are 1-based. Synthetic only.
import type { S } from "./fixtures";
import type { SimOut } from "./simulate1061";

export type TwoRunMode = "ok" | "refused" | "one" | "noeval" | "answered";

type Agreement = S["Cell"]["agreement"];
const out = (net: number, disc: number) => ({ net_total_cents: net, discount_cents: disc });

const R2: [id: string, title: string, total: number][] = [
  ["R2-01", "Exactly one earlier paid order", 250000],
  ["R2-02", "A repeat customer with a credit note", 640000],
  ["R2-03", "Repeat customer, mid-size order, again", 428000],
];

const DIFFER = new Set(["erp:S7"]);
const CLOSE = new Set(["ana:S11", "ana:R2-02"]);

function twoCell(c: S["Cell"], mode: TwoRunMode): S["Cell"] {
  const key = `${c.system}:${c.scenario}`;
  const base = { ...c, votes: null, ran: 2, differs: [], dissent: [] as S["Cell"]["dissent"] };
  const single = mode === "one" || (mode === "refused" && c.system === "erp");
  if (single) return { ...base, agreement: "single", picked: 1, ran: 1 };
  const net = c.to_be?.net_total_cents as number;
  const shift = (n: number) => out(net + n, 1000);
  // S7: only the second output, the discount, differs; the net total is the same in both runs.
  if (DIFFER.has(key) || (mode === "noeval" && key === "erp:S7"))
    return {
      ...base,
      agreement: (mode === "noeval" ? "close_call" : "differ") satisfies Agreement,
      picked: 2,
      differs: ["discount_cents"],
      dissent: [{ run: 1, as_is: c.as_is, to_be: { ...c.to_be, discount_cents: 68000 } }],
    };
  if (CLOSE.has(key))
    return {
      ...base,
      agreement: "close_call",
      picked: 2,
      differs: ["net_total_cents", "discount_cents"],
      dissent: [{ run: 1, as_is: c.as_is, to_be: shift(-25000) }],
    };
  return { ...base, agreement: "agree", picked: mode === "noeval" ? 1 : 2 };
}

const check = (name: S["RunCheckOut"]["check"], ok = true): S["RunCheckOut"] => ({
  check: name,
  ok,
  detail: ok ? "" : "Its trace didn't reach what it cites, after its retry",
});
/** Each run's own words for a system: Run 2's are the ones `systems[]` shows (it's picked, or
 * provisional on the close call); Run 1 caps per customer and reads the plan's order differently. */
const RUN1_AFTER: Record<string, string> = {
  erp: "Takes 5% off for a repeat customer, at most $500 per customer across their orders.",
  ana: "Takes the loyalty discount before the volume discount.",
};

function ownWork(sim: SimOut, system: string, n: number) {
  const s = sim.systems.find((x) => x.id === system);
  const after =
    n === 2 ? (s?.after ?? []) : [{ text: RUN1_AFTER[system] ?? "", decisions: ["D1"] }];
  return {
    today: s?.today ?? [],
    after,
    cites: s?.after?.flatMap((l) => l.cites ?? []) ?? [],
    params_read: [
      { name: "discount_rate_bp", used: true },
      { name: "cap_cents", used: n === 2 },
    ],
  };
}

const passing = (sim: SimOut, system: string, n: number): S["SimRunSystemOut"] => ({
  system,
  ok: true,
  checks: [check("cites"), check("ast"), check("execution"), check("draft")],
  ...ownWork(sim, system, n),
});

function runsOf(sim: SimOut, mode: TwoRunMode): S["SimRunOut"][] {
  const [one, two] = sim.runs;
  if (!one || !two) return [];
  const r1: S["SimRunOut"] = {
    ...one,
    n: 1,
    label: "Run 1",
    model: "workhorse",
    canonical: mode === "one",
    picked_for: mode === "one" ? ["erp", "ana"] : mode === "noeval" ? ["erp"] : [],
    systems:
      mode === "refused"
        ? [
            {
              system: "erp",
              ok: false,
              checks: [check("cites"), check("ast"), check("trace", false)],
              today: [],
              after: [],
              cites: [],
              params_read: [],
            },
            passing(sim, "ana", 1),
          ]
        : [passing(sim, "erp", 1), passing(sim, "ana", 1)],
    wrote_frame: true,
  };
  const failed = mode === "one";
  const r2: S["SimRunOut"] = {
    ...two,
    n: 2,
    label: "Run 2",
    model: "crosscheck",
    ok: !failed,
    canonical: !failed,
    picked_for: failed ? [] : mode === "noeval" ? [] : ["erp", "ana"],
    systems: failed ? [] : [passing(sim, "erp", 2), passing(sim, "ana", 2)],
    wrote_frame: false,
    failures: failed ? ["provider_error"] : [],
    failure: failed
      ? { kind: "provider_error", words: "The model didn't answer, after its retry" }
      : null,
  };
  return [r1, r2];
}

const pick = (over: Partial<S["PickOut"]> & Pick<S["PickOut"], "system">): S["PickOut"] => ({
  run: 2,
  verdict: "clear",
  by: "evaluator",
  substance: { "1": 7, "2": 11.5 },
  substance_max: 12,
  total: { "1": 13, "2": 18.5 },
  higher_on: ["logic", "params", "edge_cases"],
  reasons: [
    {
      text: "Caps the discount per order, as decided; Run 1 caps it per customer.",
      scenarios: ["S7"],
    },
    { text: "Leaves a returned order out of the count.", scenarios: ["S8"] },
  ],
  question: null,
  provisional_run: null,
  left_out: false,
  answered_by: null,
  ...over,
});

const D3 = {
  id: "q-d3",
  label: "D3",
  text: "Does the loyalty discount come off before or after the volume discount?",
  state: "open" as const,
  answer_run: null,
};

function picksOf(mode: TwoRunMode): S["PickOut"][] {
  const single = {
    verdict: "single" as const,
    by: "single" as const,
    substance: null,
    total: null,
  };
  const none = { higher_on: [], reasons: [] };
  if (mode === "one")
    return ["erp", "ana"].map((system) => pick({ system, run: 1, ...single, ...none }));
  const call = pick({
    system: "ana",
    run: null,
    verdict: "close_call",
    substance: { "1": 10.5, "2": 11 },
    total: { "1": 17, "2": 16.5 },
    higher_on: ["edge_cases"],
    reasons: [
      { text: "Takes the loyalty discount after the volume discount.", scenarios: ["S11"] },
    ],
    question: D3,
    provisional_run: 2,
  });
  if (mode === "noeval")
    return [
      pick({ ...call, by: "code", substance: null, total: null, higher_on: [], reasons: [] }),
      pick({
        system: "erp",
        run: null,
        verdict: "close_call",
        by: "code",
        substance: null,
        total: null,
        ...none,
        question: {
          ...D3,
          id: "q-d4",
          label: "D4",
          text: "Is the $500 cap per order or per customer?",
        },
        provisional_run: 1,
      }),
    ];
  if (mode === "refused") return [pick({ system: "erp", ...single, ...none }), call];
  if (mode === "answered")
    return [
      pick({ system: "erp" }),
      pick({
        ...call,
        run: 2,
        by: "answer",
        provisional_run: null,
        question: { ...D3, state: "answered", answer_run: 2 },
        answered_by: {
          id: "5f0c1e2a-7b3d-4c8e-9a1f-2d6b8e4c0a11",
          display_name: "Sofia Lindqvist",
        },
      }),
    ];
  return [pick({ system: "erp" }), call];
}

const side = (mean: number, reasons: string[] = [], scores = [mean, mean]): S["SideOut"] => ({
  mean,
  scores,
  reasons,
  scenarios: [],
});

function evaluationOf(mode: TwoRunMode, scenarios: string[]): S["EvaluationOut"] | null {
  if (mode === "one") return null;
  if (mode === "noeval")
    return { state: "failed", failed: "provider_error", overall: null, systems: [], coverage: [] };
  const erp: S["EvalSectionOut"][] = [
    {
      section: "logic",
      pick: "2",
      order_flip: false,
      runs: {
        "1": side(2, ["Caps the discount per customer, not per order."]),
        "2": side(4, ["Caps the discount per order, as decided."]),
      },
    },
    { section: "params", pick: "2", order_flip: false, runs: { "1": side(2), "2": side(4) } },
    {
      section: "edge_cases",
      pick: "2",
      order_flip: false,
      runs: { "1": side(3), "2": side(3.5, [], [3, 4]) },
    },
    {
      section: "explanation",
      pick: "both",
      order_flip: false,
      runs: { "1": side(3), "2": side(3) },
    },
  ];
  const ana: S["EvalSectionOut"][] = [
    {
      section: "logic",
      pick: "tie",
      order_flip: true,
      runs: { "1": side(3.5, [], [4, 3]), "2": side(3.5, [], [3, 4]) },
    },
    { section: "params", pick: "both", order_flip: false, runs: { "1": side(4), "2": side(4) } },
    {
      section: "edge_cases",
      pick: "2",
      order_flip: false,
      runs: { "1": side(3), "2": side(3.5, [], [3, 4]) },
    },
  ];
  return {
    state: "ok",
    failed: null,
    overall: {
      pick: "2",
      total: { "1": 30, "2": 35 },
      max: 40,
      reasons: ["Run 2 uses every decision as given.", "Both handle the euro order the same way."],
    },
    systems:
      mode === "refused"
        ? [{ system: "ana", sections: ana }]
        : [
            { system: "erp", sections: erp },
            { system: "ana", sections: ana },
          ],
    coverage: scenarios.map((s) => ({
      scenario: s,
      verdict: s === "R2-03" ? "duplicate" : "keep",
      of: s === "R2-03" ? "S1" : null,
      reasons:
        s === "R2-03" ? ["Same shape of record as S1; both runs give the same results."] : [],
      in_combined: s !== "R2-03",
    })),
  };
}

function matrixOf(cells: S["Cell"][], picks: S["PickOut"][]): S["MatrixCountsOut"] {
  const n = (a: Agreement) => cells.filter((c) => c.agreement === a).length;
  return {
    cells: cells.length,
    agree: n("agree"),
    differ: n("differ"),
    close_call: n("close_call"),
    single: n("single"),
    close_call_systems: picks.filter((p) => p.verdict === "close_call" && p.run === null).length,
    single_systems: picks.filter((p) => p.verdict === "single").map((p) => p.system),
  };
}

/** The k = 3 row as a two-run one. */
export function twoRuns(sim: SimOut, mode: TwoRunMode): SimOut {
  if (sim.state !== "ok") return sim;
  const [first] = sim.scenarios;
  const extra: S["SimScenarioOut"][] = first
    ? R2.map(([id, title, total]) => ({
        ...first,
        id,
        title,
        provenance: "generated",
        by: "run2",
        in_combined: id !== "R2-03",
        record: { ...first.record, id: `rec-${id}`, total_cents: total },
      }))
    : [];
  const scenarios = [...sim.scenarios, ...extra];
  const k3 = [
    ...sim.cells,
    ...extra.flatMap((s) =>
      ["erp", "ana"].map((system) => {
        const total = s.record?.total_cents as number;
        return {
          ...(sim.cells[0] as S["Cell"]),
          scenario: s.id,
          system,
          as_is: out(total, 0),
          to_be: out(total - 5000, 5000),
        };
      }),
    ),
  ];
  const cells = k3.map((c) => twoCell(c, mode));
  const picks = picksOf(mode);
  return {
    ...sim,
    canonical: null,
    agreement_share: null,
    scenarios,
    cells,
    runs: runsOf(sim, mode),
    picks,
    evaluation: evaluationOf(
      mode,
      scenarios.map((s) => s.id),
    ),
    matrix: matrixOf(cells, picks),
    asked: mode === "noeval" ? ["D3", "D4"] : mode === "ok" || mode === "refused" ? ["D3"] : [],
  };
}

/** A contract pinned to the two-run simulation: ERPNext from Run 2 by the evaluator; IQ Revenue
 * Plan a close call nobody chose after the round, so S11 is left out with the backend's close-call
 * reason (`contract_build._close_call`), never k = 3's majority words. */
export const CONTRACT_TWO_RUNS: Pick<S["ContractOut"], "picks" | "runs" | "excluded"> = {
  excluded: [
    {
      scenario: "S11",
      reason:
        "Close call: the two runs read IQ Revenue Plan differently, and nobody decided which is right",
    },
  ],
  picks: [
    {
      system: "erp",
      run: 2,
      verdict: "clear",
      by: "evaluator",
      substance: { "1": 7, "2": 11.5 },
      substance_max: 12,
      total: { "1": 13, "2": 18.5 },
      reasons: [{ text: "Caps the discount per order, as decided.", scenarios: ["S7"] }],
      question_label: null,
      left_out: false,
      answered_by: null,
    },
    {
      system: "ana",
      run: null,
      verdict: "close_call",
      by: "code",
      substance: { "1": 10.5, "2": 11 },
      substance_max: 12,
      total: { "1": 17, "2": 16.5 },
      reasons: [{ text: "Takes the loyalty discount after the volume discount.", scenarios: [] }],
      question_label: "D3",
      left_out: true,
      answered_by: null,
    },
  ],
  runs: [
    { label: "Run 1", model: "workhorse", picked_for: [] },
    { label: "Run 2", model: "crosscheck", picked_for: ["erp"] },
  ],
};

/** A run as ContractOut.runs lists it. */
export const runOf = (r: Pick<S["SimRunOut"], "label" | "model" | "picked_for">) => ({
  label: r.label,
  model: r.model,
  picked_for: r.picked_for,
});

/** The pinned simulation as a two-run row: no canonical run, and the matrix's counts. */
export const PINNED_TWO_RUNS: Pick<S["CrSimulationOut"], "canonical" | "matrix"> = {
  canonical: null,
  matrix: {
    cells: 11,
    agree: 9,
    differ: 1,
    close_call: 1,
    single: 0,
    close_call_systems: 0,
    single_systems: [],
  },
};
