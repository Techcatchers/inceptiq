// CR-1061's Contract page API, as one function both MSW (Vitest) and page.route (Playwright) call.
// A world holds the contract's state and who is signed in; signing records the signature as the
// backend would.
import { CONTRACT_TWO_RUNS, PINNED_TWO_RUNS, runOf } from "./simulate-two-runs";
import {
  at,
  conformance,
  CR_ID,
  DECISIONS,
  DRAFTS,
  EXCLUDED,
  FP1,
  FP2,
  OUTCOMES,
  PROPOSED,
  S12,
  SYSTEMS,
  UNTOUCHED,
} from "./contract1061";
import { FLOW } from "./contract1061-flow";
import { rederived, runChecks, tick, type RederiveWorld } from "./contract-rederive";
import { withMemory, withMemorySim, type Memory } from "./contract-memory";
import { allSigned, crAlone, signOff, type SignerWorld } from "./contract-signers";
import { NO_LINEAGE, PEOPLE, type S } from "./fixtures";
import { stageOf } from "./stage";

type ContractState =
  /** No contract yet: 404. */
  | "none"
  /** v1 in sign-off; two of three signed, conformance not run. */
  | "signing"
  /** Every signature in; ERPNext fails, the plan waits for its model change. */
  | "signed"
  /** After the ERPNext fix: ERPNext passes; the plan still waits. */
  | "fixed"
  /** v2 after S12 was kept: signatures reset. */
  | "v2"
  /** The contract fails to load. */
  | "fail";

export interface ContractWorld extends RederiveWorld, SignerWorld {
  state: ContractState;
  /** No drafts and nothing untouched: those parts' empty states. */
  bare?: boolean;
  /** Carry the change flow, which today's ContractOut doesn't (gap G9). */
  withFlow?: boolean;
  /** Signing answers with this refusal: 409 (the version moved) or 403. */
  signRefused?: 403 | 409;
  /** The pinned simulation answers 503. */
  simDown?: boolean;
  /** With `none`: a version was built before, so the timeline has a `contract_built` event. */
  built?: boolean;
  /** One param is assumed, not decided. */
  assumed?: boolean;
  /** The pinned simulation answers 404. */
  simGone?: boolean;
  /** The CR's stage outright (test/stage.ts reads the rest from the world). */
  crStage?: S["CrStage"];
  /** ADR 0015: what it inherits, a sign-off hold, or a system replaced (test/contract-memory.ts). */
  memory?: Memory;
  /** Run again from the sign-off hold, accepted. */
  reruns?: number;
  /** The pinned simulation's `can_rerun`: the owner may run PROTOLAB again from the hold. */
  canRerun?: boolean;
  /** Pinned to a two-run simulation: its picks and runs (test/simulate-two-runs.ts's). */
  twoRun?: boolean;
}

export const contractWorld = (over: Partial<ContractWorld> = {}): ContractWorld => ({
  state: "signing",
  user: "tomas.ferreira",
  signed: null,
  ...over,
});

const NO_REASON: S["VersionReason"] = { added: [], removed: [], decisions: [], by: null };

function history(w: ContractWorld): S["VersionOut"][] {
  const v1: S["VersionOut"] = {
    version: 1,
    fingerprint: FP1,
    status: w.state === "v2" ? "superseded" : w.state === "signing" ? "in_sign_off" : "signed",
    created_at: at("14:40"),
    changed: ["D1", "D2", "D3"],
    removed: [],
    reason: NO_REASON,
    superseded_at: null,
  };
  if (w.state !== "v2") return [v1];
  return [
    { ...v1, superseded_at: at("14:59") },
    {
      version: 2,
      fingerprint: FP2,
      status: "in_sign_off",
      created_at: at("15:01"),
      changed: [],
      removed: [],
      reason: {
        added: ["S12"],
        removed: [],
        decisions: [],
        by: { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" },
      },
      superseded_at: null,
    },
  ];
}

/** What changes between v1 and v2. */
const VERSION = {
  1: {
    fingerprint: FP1,
    simulation_id: "SIM-0007",
    code_hash: "c91f3a0e7b2d",
    created_at: at("14:40"),
  },
  2: {
    fingerprint: FP2,
    simulation_id: "SIM-0008",
    code_hash: "3b8e2c1f00aa",
    created_at: at("15:01"),
  },
};

const STATEMENT =
  "Orders from customers with at least one earlier paid order that wasn't returned get 5% off the price after volume discounts, at most $500 per order. Every other order is priced as today.";

const CONFORMANCE: Partial<Record<ContractState, S["Conformance"]>> = {
  signed: conformance(false),
  fixed: conformance(true),
};

/** The untouched systems, drafts and proposed structure; none in a bare world. */
const extras = (w: ContractWorld) =>
  w.bare
    ? { untouched: [], drafts: [], proposed: [] }
    : { untouched: UNTOUCHED, drafts: DRAFTS, proposed: PROPOSED };

/** A k = 3 simulation pins no picks (ADR 0012 §12.9); a two-run one, its picks and left-out case. */
const runParts = (w: ContractWorld) =>
  w.twoRun ? CONTRACT_TWO_RUNS : { picks: [], runs: RUNS.map(runOf) };

export function contract(w: ContractWorld): S["ContractOut"] {
  const v2 = w.state === "v2";
  const signers = signOff(w, v2 ? 2 : 1);
  const signed = !v2 && allSigned(w, signers.signatures);
  const base: S["ContractOut"] = {
    cr_id: CR_ID,
    version: v2 ? 2 : 1,
    ...VERSION[v2 ? 2 : 1],
    status: signed ? "signed" : "in_sign_off",
    statement: STATEMENT,
    outcomes: v2 ? [...OUTCOMES, S12] : OUTCOMES,
    excluded: EXCLUDED,
    params: w.assumed
      ? [{ name: "loyalty_cap_cents", value: 50000, source: { assumed: [50000, 25000] } }]
      : [],
    decisions: DECISIONS,
    systems: SYSTEMS,
    ...extras(w),
    ...signers,
    history: history(w),
    conformance: CONFORMANCE[w.state] ?? null,
    conformance_at: signed ? at("15:20") : null,
    signed_at: signed ? at("15:20") : null,
    flow: null,
    ...runParts(w),
  };
  return withMemory(w.memory, rederived(w, w.withFlow ? { ...base, flow: FLOW } : base));
}

const scenario = ([id, kind, title, provenance]: [
  string,
  S["ScenarioKind"],
  string,
  string,
]): S["SimScenarioOut"] => ({
  id,
  kind,
  title,
  provenance,
  record: null,
  exercises: ["D1"],
  by: provenance.startsWith("kept:") ? "kept" : "run1",
  in_combined: true,
});

const SCENARIOS: [string, S["ScenarioKind"], string, string][] = [
  ["S1", "normal", "Repeat customer, mid-size order", "planning:ana"],
  ["S2", "normal", "First order, not a repeat customer", "planning:ana"],
  ["S3", "normal", "Repeat customer with a volume discount", "planning:ana"],
  ["S4", "boundary", "Exactly one earlier paid order", "planning:ana"],
  ["S5", "boundary", "Discount lands exactly on the cap", "planning:ana"],
  ["S6", "boundary", "One cent past the cap", "planning:ana"],
  ["S7", "normal", "Large order, the cap applies", "connection:db"],
  ["S8", "exception", "The only earlier order was returned", "connection:db"],
  ["S9", "exception", "The earlier order is still unpaid", "connection:db"],
  ["S10", "exception", "A fully promoted order, total $0", "generated"],
  ["S11", "exception", "An order in euros", "generated"],
];
const KEPT: [string, S["ScenarioKind"], string, string] = [
  "S12",
  "normal",
  "Northgate Clinics, 2 earlier paid orders",
  "kept:per_sofia.lindqvist",
];

const DISSENT: S["Dissent"][] = [
  { run: 2, as_is: null, to_be: { net_total_cents: 1210000, discount_cents: 50000 } },
  { run: 3, as_is: null, to_be: { net_total_cents: 1197000, discount_cents: 63000 } },
];

function simCell(id: string): S["Cell"] {
  const split = id === "S11";
  const majority = id === "S7";
  return {
    scenario: id,
    system: "erp",
    agreement: split ? "disagree" : majority ? "majority" : "agreed",
    votes: split ? 1 : majority ? 2 : 3,
    ran: 3,
    as_is: null,
    to_be: split ? { net_total_cents: 1213704, discount_cents: 46296 } : null,
    trace: {},
    dissent: split ? DISSENT : [],
  };
}

/** A k = 3 run: the first sets every figure (``canonical``), so it's picked for the one system. */
const run = (n: number, model: string, code_hash: string): S["SimRunOut"] => ({
  n,
  label: `Run ${String(n)}`,
  model,
  ok: true,
  code_hash,
  canonical: n === 1,
  picked_for: n === 1 ? ["erp"] : [],
  code: [],
  systems: [],
  failures: [],
  failure: null,
  wrote_frame: false, // k = 3 rows record no frame writer
});

const RUNS: S["SimRunOut"][] = [
  run(1, "Claude", "c91f3a0e7b2d"),
  run(2, "Claude", "5e07b4d11aa0"),
  run(3, "Gemini", "a2d61f9b03cc"),
];

export const simulation = (w: ContractWorld) => withMemorySim(w, pinned(w));

function pinned(w: ContractWorld): S["CrSimulationOut"] {
  const v2 = w.state === "v2";
  const kept = { ...scenario(KEPT), added_by: "Sofia Lindqvist" };
  const all = v2 ? [...SCENARIOS.map(scenario), kept] : SCENARIOS.map(scenario);
  return {
    id: VERSION[v2 ? 2 : 1].simulation_id,
    fingerprint: VERSION[v2 ? 2 : 1].fingerprint,
    state: "ok",
    phase: "done",
    at: at("14:33"),
    held: { held: true, reason: null },
    error_kind: null,
    statement: null,
    record_schema: null,
    outputs: [
      { name: "net_total_cents", type: "int", unit: "USD cents" },
      { name: "discount_cents", type: "int", unit: "USD cents" },
    ],
    params: [],
    scenarios: all,
    systems: [
      {
        id: "erp",
        label: "ERPNext",
        kind: "code",
        commit: "a41c9e2",
        roles: ["change_target"],
        drafts: [],
      },
      {
        id: "db",
        label: "uat-db",
        kind: "database",
        commit: "15:20",
        roles: ["new_structure"],
        drafts: [],
      },
      {
        id: "ana",
        label: "IQ Revenue Plan",
        kind: "planning",
        commit: "15:20",
        roles: ["change_target"],
        drafts: [],
      },
    ],
    cells: all.map((s) => simCell(s.id)),
    agreement_share: 0.9,
    canonical: 0,
    sandbox_calls: 198,
    finding: null,
    runs: RUNS,
    picks: [],
    evaluation: null,
    matrix: null,
    asked: [],
    flow: null,
    proposed: [],
    can_rerun: false,
    last_ok_id: null,
    refusals: null,
    // A two-run simulation: no canonical run; the headline's counts are the matrix's.
    ...(w.twoRun ? PINNED_TWO_RUNS : {}),
  };
}

function versionOf(w: ContractWorld): number | null {
  if (w.state === "none") return null;
  return w.state === "v2" ? 2 : 1;
}

function contractCr(w: ContractWorld): S["CrOut"] {
  const out = contractCrOut(w);
  const me = PEOPLE.find((p) => p.login === w.user)?.id ?? "";
  // Tomás signs for Finance while a version is in sign-off.
  const signs = w.user === "tomas.ferreira" && (w.state === "signing" || w.state === "v2");
  return { ...out, stage: w.crStage ?? stageOf(out, { me, signs }) };
}

function contractCrOut(w: ContractWorld): Omit<S["CrOut"], "stage"> {
  const signed = ["signed", "fixed"].includes(w.state) || Boolean(w.alone);
  return {
    id: CR_ID,
    project_id: "prj_comp",
    title: "Give repeat customers 5% off, at most $500 per order, from 1 Jan 2027",
    text: "Give repeat customers 5% off, at most $500 per order, from 1 Jan 2027.",
    owner: { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" },
    created_at: at("09:12"),
    status:
      w.state === "none" ? "in_business_review" : signed ? "in_development" : "awaiting_approvals",
    status_at: signed ? at("15:20") : w.state === "v2" ? at("15:01") : at("14:40"),
    change_type: "logic_change",
    card_version: 7,
    fingerprint: w.state === "v2" ? FP2 : FP1,
    risk: { level: 4, label: "High", phase: signed ? "final" : "provisional" },
    counts: { questions: 3, answered: 3, needs_you: 0 },
    run: {
      stage: "explore",
      state: "idle",
      error_kind: null,
      started_at: null,
      cancelled: null,
      edited: null,
      edit_locked_at: at("14:40"),
      can_cancel: false,
      can_edit: false,
      can_run_again: false,
      rereading: false,
    },
    unavailable: { impact: null, change: null, responsible: null },
    behaviour_approval:
      w.state === "none"
        ? null
        : {
            by: { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" },
            at: w.state === "v2" ? at("15:01") : at("14:40"),
            fingerprint: w.state === "v2" ? FP2 : FP1,
            simulation_id: "SIM-0007",
          },
    auto_route_departments: [],
    auto_route_people: [],
    sees_expense: false,
    unapproved: [],
    external: null,
    contract_version: versionOf(w),
    approved_alone: crAlone(w),
    archived: null,
    can_archive: w.user === "sofia.lindqvist" && !signed,
    can_unarchive: false,
    ...NO_LINEAGE,
  };
}

export interface Reply {
  status: number;
  body?: unknown;
}

type Handler = (w: ContractWorld, body: unknown) => Reply;

function readContract(w: ContractWorld): Reply {
  if (w.state === "fail") return { status: 503, body: { detail: "The database is unavailable." } };
  if (w.state === "none") return { status: 404, body: { detail: "No contract yet." } };
  tick(w);
  return { status: 200, body: contract(w) };
}

const BUILT: S["EventOut"] = {
  id: 41,
  type: "contract_built",
  at: at("14:40"),
  actor: { kind: "agent", id: "agent:PACTIQ@0.1.0", name: "PACTIQ", role: "0.1.0" },
  reason: null,
  evidence: [],
  from_status: null,
  to_status: null,
  roles: null,
  department: null,
  person: null,
  question_label: null,
  version: 1,
};

const ROUTES: Record<string, Handler> = {
  "GET /timeline": (w) => ({ status: 200, body: w.built ? [BUILT] : [] }),
  "GET ": (w) => ({ status: 200, body: contractCr(w) }),
  "GET /simulation": (w) =>
    w.simGone
      ? { status: 404, body: { detail: "No such simulation on this request." } }
      : w.simDown
        ? { status: 503, body: { detail: "The database is unavailable." } }
        : { status: 200, body: simulation(w) },
  "GET /contract": readContract,
  "POST /simulation": (w) => {
    w.reruns = (w.reruns ?? 0) + 1;
    return { status: 202, body: { id: CR_ID, status: "in_business_review" } };
  },
  "POST /contract/signatures": (w, body) => {
    if (w.signRefused === 409) {
      w.state = "v2";
      return { status: 409, body: { detail: "The contract moved to v2 while you signed." } };
    }
    if (w.signRefused === 403)
      return { status: 403, body: { detail: "Finance has signed this version." } };
    w.signed = body as S["SignIn"];
    return { status: 200, body: contract(w) };
  },
  // Run checks re-derives ERPNext at the fix commit (contract-rederive.ts).
  "POST /contract/conformance": (w) => ({ status: runChecks(w), body: contract(w) }),
};

/** The reply for one request, or null for a route this world doesn't serve. */
export function contractReply(
  w: ContractWorld,
  req: { method: string; path: string; body: unknown },
): Reply | null {
  const base = `/api/crs/${CR_ID}`;
  if (!req.path.startsWith(base)) return null;
  const handle = ROUTES[`${req.method} ${req.path.slice(base.length)}`];
  return handle ? handle(w, req.body) : null;
}
