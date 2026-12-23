// CR-1061's generic simulation (the generic-simulate design): the
// loyalty discount in ERPNext, its database and the IQ Revenue Plan, shaped as lib/api/schema.d.ts
// declares CrSimulationOut. Money is integer "USD cents", as the sandbox returns it; the flow's step
// values are the API's display strings. Provenance is `generated`, `connection:<id>` or `kept:<person
// uuid>`, as the backend documents; a kept scenario is `K-<8 hex>`. Synthetic only.
import { DRAFTS } from "./contract1061";
import { FLOW } from "./contract1061-flow";
import type { S } from "./fixtures";

export const SIM_CR = "CR-1061";
export const at = (hm: string) => `2026-11-15T${hm}:00Z`;

export type SimOut = S["CrSimulationOut"];

const USD = "USD cents";
const ERP_SLICE = [
  "def apply_price_discount_rule(pricing_rule, item_details, args):",
  '    if pricing_rule.rate_or_discount == "Discount Percentage":',
  "        item_details.discount_percentage = pricing_rule.discount_percentage",
  "    return item_details",
].join("\n");

const ERP_REF = "erpnext/accounts/doctype/pricing_rule/pricing_rule.py#apply_price_discount_rule";

const drafts = (system: string) => DRAFTS.filter((d) => d.system === system);

export const SYSTEMS: S["SimSystemOut"][] = [
  {
    id: "erp",
    label: "ERPNext",
    kind: "code",
    commit: "a41c9e2",
    roles: ["change_target"],
    drafts: drafts("erp"),
    sources: [
      {
        ref: ERP_REF,
        path: "erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
        start_line: 412,
        text: ERP_SLICE,
      },
    ],
    today: [{ text: "Applies the best-matching pricing rule's discount.", decisions: [] }],
    after: [
      {
        text: "Takes 5% off the order for a customer with at least one earlier paid order, at most $500 per order.",
        decisions: ["D1", "D2"],
        cites: [
          {
            ref: ERP_REF,
            lines: [413, 414],
          },
        ],
      },
    ],
    structure: "agreed",
  },
  {
    id: "db",
    label: "uat-db",
    kind: "database",
    commit: "15:20",
    roles: ["data_source", "new_structure"],
    drafts: drafts("db"),
    today: [{ text: "Holds invoices with their customer, status and return flag." }],
    after: [{ text: "Also holds each customer's loyalty tier.", decisions: ["D1"] }],
    structure: "agreed",
  },
  {
    id: "ana",
    label: "IQ Revenue Plan",
    kind: "planning",
    commit: "14:33",
    roles: ["change_target", "new_structure"],
    drafts: drafts("ana"),
    sources: [
      {
        ref: "REV01.Net Price",
        path: "IQ Revenue Plan/REV01/Net Price",
        start_line: 1,
        text: "Gross Price - Volume Discount",
      },
    ],
    today: [{ text: "Net Price is the gross price minus the volume discount." }],
    after: [{ text: "Also takes off the same loyalty discount.", decisions: ["D1", "D3"] }],
    structure: "disagree",
    structure_reason: "Run 3 put Loyalty Eligible? by Customer and Month, not by Customer.",
  },
];

const FIELDS: S["RecordField"][] = [
  { name: "customer", type: "str" },
  { name: "earlier_paid", type: "int" },
  { name: "total_cents", type: "int", unit: USD },
  { name: "currency", type: "enum", values: ["USD", "EUR"] },
  { name: "loyalty_eligible", type: "bool", proposed: "IQ Revenue Plan.Loyalty Eligible?" },
];

type Row = [id: string, kind: S["ScenarioKind"], title: string, provenance: string, total: number];
export const ROWS: Row[] = [
  ["S1", "normal", "Repeat customer, mid-size order", "connection:db", 428000],
  ["S2", "normal", "First order, not a repeat customer", "connection:db", 196000],
  ["S5", "boundary", "Discount lands exactly on the cap", "connection:ana", 1000000],
  ["S7", "normal", "Large order, the cap applies", "connection:ana", 1840000],
  ["S8", "exception", "The only earlier order was returned", "generated", 310000],
  ["S11", "exception", "An order in euros", "generated", 1260000],
];

/** The discount the mock's sandbox gives: 5%, at most $500, for a repeat customer. */
const discountOf = (total: number, repeat: boolean) =>
  repeat ? Math.min(Math.round(total * 0.05), 50000) : 0;

const repeatOf = (id: string) => !["S2", "S8"].includes(id);

function scenario([id, kind, title, provenance, total]: Row): S["SimScenarioOut"] {
  const kept = provenance.startsWith("kept");
  return {
    id,
    kind,
    title,
    provenance,
    added_by: kept ? "Sofia Lindqvist" : null,
    // core/cr/kept.py: the example is `kept:<cr>:<sha256>`, its scenario `K-<the sha's first 8>`.
    example_id: kept ? `kept:${SIM_CR}:${id.slice(2)}${"0".repeat(56)}` : null,
    by: kept ? "kept" : "run1",
    in_combined: true,
    record: {
      id: `rec-${id}`,
      customer: `C-0${id.slice(1).padStart(3, "0")}`,
      earlier_paid: repeatOf(id) ? 2 : 0,
      total_cents: total,
      currency: id === "S11" ? "EUR" : "USD",
      loyalty_eligible: repeatOf(id),
    },
    exercises: id === "S1" || id === "S2" ? ["D1"] : ["D2"],
  };
}

const out = (net: number, disc: number) => ({ net_total_cents: net, discount_cents: disc });

/** One scenario × system cell: as is, to be, and how the runs agreed. */
export function cell(
  { id, system, total }: { id: string; system: string; total: number },
  over: Partial<S["Cell"]> = {},
): S["Cell"] {
  const disc = discountOf(total, repeatOf(id));
  return {
    scenario: id,
    system,
    agreement: "agreed",
    votes: 3,
    ran: 3,
    waits_for: [],
    as_is: out(total, 0),
    to_be: out(total - disc, disc),
    trace: { as_is: [], to_be: [] },
    dissent: [],
    ...over,
  };
}

/** S7's plan cell is 2 of 3; S11 has no majority anywhere. */
function cellsFor([id, , , , total]: Row): S["Cell"][] {
  return ["erp", "ana"].map((system) => {
    if (id === "S7" && system === "ana")
      return cell(
        { id, system, total },
        {
          agreement: "majority",
          votes: 2,
          dissent: [{ run: 3, as_is: out(total, 0), to_be: out(1822000, 18000) }],
        },
      );
    if (id === "S11")
      return cell(
        { id, system, total },
        {
          agreement: "disagree",
          votes: 1,
          dissent: [
            { run: 2, as_is: out(total, 0), to_be: out(1210000, 50000) },
            { run: 3, as_is: out(total, 0), to_be: out(1197000, 63000) },
          ],
        },
      );
    return cell({ id, system, total });
  });
}

/** The change each run drafted (RunDraftOut): ERPNext's patch to the cited slice, and the plan's new
 * Net Price formula. Run 3 wrote none, so its Change tab says so. */
const DRAFT: Record<string, S["RunDraftOut"]> = {
  erp: {
    kind: "code",
    target_ref: ERP_REF,
    text: [
      "--- a/erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
      "+++ b/erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
      "@@ -412,4 +412,7 @@ def apply_price_discount_rule(pricing_rule, item_details, args):",
      " def apply_price_discount_rule(pricing_rule, item_details, args):",
      '     if pricing_rule.rate_or_discount == "Discount Percentage":',
      "         item_details.discount_percentage = pricing_rule.discount_percentage",
      "+    if is_repeat_customer(args.customer):",
      "+        loyalty = min(args.total * params.loyalty_rate, params.loyalty_cap)",
      "+        item_details.discount_amount = (item_details.discount_amount or 0) + loyalty",
      "     return item_details",
      "",
    ].join("\n"),
  },
  ana: {
    kind: "planning_formula",
    target_ref: "REV01.Net Price",
    text: "Gross Price - Volume Discount - IF 'Loyalty Eligible?' THEN MIN(Gross Price * 'Loyalty Rate', 'Loyalty Cap') ELSE 0",
  },
};

const code = (system: string, run: number) => ({
  system,
  as_is: `def run(record, params):\n    # ${system} today, run ${String(run)}\n    return {"outputs": {}, "trace": []}`,
  to_be: `def run(record, params):\n    # ${system} after, run ${String(run)}\n    return {"outputs": {}, "trace": []}`,
  draft: run < 3 ? (DRAFT[system] ?? null) : null,
});

// Run references are 1-based, as `runs[].n` (dissent too).
const RUNS: S["SimRunOut"][] = [
  ["workhorse", "c91f3a0e7b2d"],
  ["workhorse", "5e07b4d11aa0"],
  ["crosscheck", "a2d61f9b03cc"],
].map(([model = "", hash = ""], i) => ({
  n: i + 1,
  label: `Run ${String(i + 1)}`,
  model,
  ok: true,
  code_hash: hash,
  canonical: i === 0,
  picked_for: i === 0 ? ["erp", "db", "ana"] : [], // k = 3: the canonical run sets every system
  code: [code("erp", i + 1), code("ana", i + 1)],
  systems: [],
  failures: [],
  failure: null,
  wrote_frame: i === 0,
}));

export const PROPOSED: S["ProposedPin"][] = [
  {
    system: "db",
    objects: [
      {
        why: "Who is a repeat customer.",
        table: "loyalty_tier",
        name: "customer",
        type: "text",
        nullable: false,
      },
      {
        why: "Who is a repeat customer.",
        table: "loyalty_tier",
        name: "tier",
        type: "text",
        nullable: false,
      },
    ],
    sha256: "a".repeat(64),
  },
  {
    system: "ana",
    objects: [
      {
        why: "Who is a repeat customer.",
        module: "REV01",
        name: "Loyalty Eligible?",
        format: "Boolean",
        dimensions: ["Customer"],
      },
    ],
    sha256: "b".repeat(64),
  },
];

/** The flow as the API sends it: every node with its object and shape, null when it has none. */
const SIM_FLOW: S["Flow"] = {
  ...FLOW,
  nodes: FLOW.nodes.map((n) => ({ ...n, object: n.object ?? null, shape: n.shape ?? null })),
};

/** CR-1061's simulation with these rows, ok, at 14:34. */
export function okSimulation(rows: Row[], id = "SIM-0007"): SimOut {
  return {
    id,
    fingerprint: "4be07d2c9a11f0e83d5b27c46e90a1f2",
    state: "ok",
    phase: "done",
    at: at("14:34"),
    held: { held: true, reason: null },
    error_kind: null,
    statement:
      "Orders from customers with at least one earlier paid order get 5% off, at most $500 per order.",
    record_schema: { entity: "order", fields: FIELDS },
    outputs: [
      { name: "net_total_cents", type: "int", unit: USD },
      { name: "discount_cents", type: "int", unit: USD },
    ],
    params: [{ name: "discount_rate_bp", value: 500, source: { request: "5% loyalty discount" } }],
    scenarios: rows.map(scenario),
    systems: SYSTEMS,
    cells: rows.flatMap(cellsFor),
    agreement_share: 0.83,
    canonical: 0,
    sandbox_calls: 132,
    finding: null,
    runs: RUNS,
    picks: [],
    evaluation: null,
    matrix: null,
    asked: [],
    flow: SIM_FLOW,
    proposed: PROPOSED,
    can_rerun: true,
    last_ok_id: null,
    refusals: null,
  };
}
