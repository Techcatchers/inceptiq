// CR-1061's contract (the generic-simulate design): the loyalty
// discount across ERPNext, its database and the IQ Revenue Plan, shaped as lib/api/schema.d.ts
// declares ContractOut and CrSimulationOut. The fields ADR 0012 §9 adds that the API doesn't serve yet
// (features/contract/schemas.ts, PENDING) ride along as `Pending`, so the page's every part renders.
// Synthetic only.
import type { S } from "./fixtures";

export const CR_ID = "CR-1061";
export const FP1 = "4be07d2c9a11f0e83d5b27c46e90a1f2";
export const FP2 = "7c1e9b04d2a6f1c3e85b90a7d41f2e63";
export const at = (hm: string) => `2026-11-15T${hm}:00Z`;

const ERP = "erp";
const DB = "db";
const ANA = "ana";

const assertion = (scenario: string, text: string, expected: number): S["Assertion"] => ({
  scenario,
  record_id: `rec-${scenario}`,
  inputs: { total_cents: 428000, earlier_paid: 3 },
  expected: { discount_cents: expected },
  text,
});

const ERP_ASSERTIONS = [
  assertion("S1", "assert loyalty_discount(order(4280.00, earlier=3)) == 214.00", 21400),
  assertion("S5", "assert loyalty_discount(order(10000.00, earlier=2)) == 500.00", 50000),
  assertion("S6", "assert loyalty_discount(order(10000.20, earlier=2)) == 500.00", 50000),
  assertion("S8", "assert loyalty_discount(order(3100.00, earlier=1, returned=1)) == 0", 0),
];
const DB_ASSERTIONS = [
  assertion(
    "S1",
    "SELECT c.name FROM tabCustomer c WHERE NOT EXISTS (SELECT 1 FROM loyalty_tier t WHERE t.customer = c.name)",
    0,
  ),
];
const ANA_ASSERTIONS = [
  assertion("S1", "Net Price · C-0418 · O-24117 · $4,066.00", 406600),
  assertion("S4", "Net Price · C-0611 · O-24140 · $2,280.00", 228000),
  assertion("S7", "Net Price · C-0144 · O-24152 · $17,900.00", 1790000),
];

export const SYSTEMS: S["ContractSystemOut"][] = [
  {
    id: ERP,
    label: "ERPNext",
    kind: "code",
    source: "code@a41c9e2",
    roles: ["change_target"],
    touched: [
      { ref: "apply_price_discount_rule", kind: "function" },
      { ref: "tabSales Invoice.customer", kind: "column" },
      { ref: "tabSales Invoice.status", kind: "column" },
      { ref: "tabSales Invoice.is_return", kind: "column" },
    ],
    change_kinds: ["code"],
    assertions: ERP_ASSERTIONS,
    assertion_count: 4,
    conformance: { pass: 4, fail: 6, not_run: 0 },
  },
  {
    id: DB,
    label: "uat-db",
    kind: "database",
    source: "schema@15:20",
    roles: ["data_source", "new_structure"],
    touched: [{ ref: "loyalty_tier", kind: "proposed" }],
    change_kinds: ["db_schema"],
    assertions: DB_ASSERTIONS,
    assertion_count: 1,
    conformance: { pass: 0, fail: 0, not_run: 0 },
  },
  {
    id: ANA,
    label: "IQ Revenue Plan",
    kind: "planning",
    source: "formulas@15:20",
    roles: ["change_target", "new_structure", "data_source"],
    touched: [
      { ref: "Net Price", kind: "line_item" },
      { ref: "Loyalty Eligible?", kind: "proposed" },
    ],
    change_kinds: ["planning_formula", "planning_model"],
    assertions: ANA_ASSERTIONS,
    assertion_count: 3,
    conformance: { pass: 4, fail: 0, not_run: 6 },
  },
];

const TITLES: [string, S["ScenarioKind"], string, number, number][] = [
  ["S1", "normal", "Repeat customer, mid-size order", 406600, 21400],
  ["S2", "normal", "First order, not a repeat customer", 196000, 0],
  ["S3", "normal", "Repeat customer with a volume discount", 555750, 29250],
  ["S4", "boundary", "Exactly one earlier paid order", 228000, 12000],
  ["S5", "boundary", "Discount lands exactly on the cap", 950000, 50000],
  ["S6", "boundary", "One cent past the cap", 950020, 50000],
  ["S7", "normal", "Large order, the cap applies", 1790000, 50000],
  ["S8", "exception", "The only earlier order was returned", 310000, 0],
  ["S9", "exception", "The earlier order is still unpaid", 275000, 0],
  ["S10", "exception", "A fully promoted order, total $0", 0, 0],
];

export const OUTCOMES: S["Outcome"][] = TITLES.map(([scenario, , , net, disc]) => ({
  scenario,
  outputs: { net_total_cents: net, discount_cents: disc },
}));

const S12: S["Outcome"] = {
  scenario: "S12",
  outputs: { net_total_cents: 1375000, discount_cents: 50000 },
};

export const EXCLUDED: S["ExcludedScenario"][] = [
  {
    scenario: "S11",
    reason:
      "The three runs read the $500 cap three ways in another currency, so no outcome had a majority.",
  },
];

const ERP_FAILS: Record<string, string> = {
  S1: "D1",
  S3: "D1",
  S4: "D1",
  S5: "cap",
  S6: "cap",
  S7: "cap",
};

const TRACES: S["Traces"] = {
  as_is: [{ step: 1, label: "net_cents", value: 428000, node: "rule", uses: [] }],
  to_be: [
    { step: 1, label: "earlier", value: 3, node: "inv", uses: [] },
    { step: 2, label: "disc_cents", value: 21400, node: "rule", uses: [1] },
  ],
};
const PASS_CELL = { waits_for: [], breaks: [], cites: [], traces: TRACES };

/** ERPNext's cell: a fail on the decision it breaks until the fix, then a pass. */
function erpCell(o: S["Outcome"], fixed: boolean): S["ConformanceCell"] {
  const breaks = fixed ? undefined : ERP_FAILS[o.scenario];
  const cites = [{ ref: "erpnext/accounts/pricing_rule.py", lines: [425, 438] }];
  const base = { ...PASS_CELL, scenario: o.scenario, system: ERP, cites, to_be: o.outputs };
  if (!breaks) return { ...base, status: "pass", as_is: o.outputs };
  return {
    ...base,
    status: "fail",
    breaks: [breaks],
    as_is: { net_total_cents: 428000, discount_cents: 0 },
  };
}

/** The plan's cell: waiting for its new line item wherever the rule applies, else a pass. */
function anaCell(o: S["Outcome"]): S["ConformanceCell"] {
  const base = {
    ...PASS_CELL,
    scenario: o.scenario,
    system: ANA,
    as_is: o.outputs,
    to_be: o.outputs,
  };
  return o.scenario in ERP_FAILS
    ? { ...base, status: "waits_structure", waits_for: ["Loyalty Eligible?"] }
    : { ...base, status: "pass" };
}

export function conformance(fixed: boolean): S["Conformance"] {
  return {
    cells: OUTCOMES.flatMap((o) => [erpCell(o, fixed), anaCell(o)]),
    rederived: fixed ? [{ system: ERP, commit: "b72e0d1", code_hashes: [], at: at("15:40") }] : [],
    rederiving: [],
  };
}

const decision = ([label, key, question, value, by, hm]: [
  string,
  string,
  string,
  string,
  string,
  string,
]): S["DecisionCapture"] => ({
  id: `D-020${label.slice(1)}`,
  label,
  key,
  question,
  value,
  decided_by: `per_${by}`,
  decided_at: at(hm),
  status: "decided",
  reused_from: null,
  sources: [],
  exercised_by: ["S1", "S4"],
});

export const DECISIONS: S["DecisionCapture"][] = [
  decision([
    "D1",
    "rules.repeat_customer",
    "Who counts as a repeat customer?",
    "A repeat customer has at least 1 earlier paid order.",
    "sofia.lindqvist",
    "13:52",
  ]),
  decision([
    "D2",
    "rules.returns",
    "Does a returned order count as an earlier order?",
    "A returned order doesn't count as an earlier order.",
    "aisha.karim",
    "14:05",
  ]),
  decision([
    "D3",
    "rules.after_volume",
    "Does the loyalty discount come before or after the volume discount?",
    "The loyalty discount comes after the volume discount.",
    "tomas.ferreira",
    "14:11",
  ]),
];

export const UNTOUCHED = [
  { system: "HubSpot", why: "Connected to comp-fy27, but this request doesn't read or change it." },
  {
    system: "Microsoft 365",
    why: "Connected to comp-fy27, but this request doesn't read or change it.",
  },
];

export const DRAFTS: S["ContractDraft"][] = [
  {
    system: ERP,
    kind: "code",
    target: "…/pricing_rule.py",
    changes:
      "@@ pricing_rule.py L435-L436 @@\n-            item_details[field] += value\n+            item_details[field] += value + loyalty_discount(args, field)",
    assertions: ERP_ASSERTIONS,
    why: "ERPNext owns the pricing rule and the invoices it reads.",
    decisions: ["D1", "D2", "D3"],
  },
  {
    system: DB,
    kind: "db_schema",
    target: "uat-db",
    // A stub sentence until ADR 0013 renders the DDL.
    changes:
      "New table loyalty_tier: the migration is drafted once the database plugin renders it.",
    assertions: DB_ASSERTIONS,
    why: "Only the database can hold loyalty status, so the plan can import it.",
    decisions: ["D1", "D2"],
  },
  {
    system: ANA,
    kind: "planning_model",
    target: "new line items · the proposed structure",
    changes:
      "+ REV01.Loyalty Eligible?  Boolean, by Customer\n+ REV01.Loyalty Discount  Number, by Order",
    assertions: [],
    why: "The plan needs to know who is a repeat customer.",
    decisions: ["D1"],
  },
  {
    system: ANA,
    kind: "planning_formula",
    target: "Net Price",
    changes: "Gross Price - Volume Discount - Loyalty Discount",
    assertions: ANA_ASSERTIONS,
    why: "The plan's Net Price computes the price the plan reports.",
    decisions: ["D1", "D3"],
  },
];

const column = (name: string, type: S["ColumnType"]): S["ProposedColumn"] => ({
  why: "Loyalty status, which no source holds.",
  decisions: ["D1"],
  table: "loyalty_tier",
  name,
  type,
  nullable: false,
  references: name === "customer" ? { table: "tabCustomer", column: "name" } : null,
});

export const PROPOSED: S["ProposedPin"][] = [
  {
    system: DB,
    objects: [column("customer", "text"), column("tier", "text"), column("since", "date")],
    sha256: "a".repeat(64),
  },
  {
    system: ANA,
    objects: [
      {
        why: "Who is a repeat customer.",
        decisions: ["D1"],
        module: "REV01",
        name: "Loyalty Eligible?",
        format: "Boolean",
        dimensions: ["Customer"],
      },
      {
        why: "The discount.",
        decisions: ["D1", "D3"],
        module: "REV01",
        name: "Loyalty Discount",
        format: "Number",
        dimensions: ["Order"],
      },
    ],
    sha256: "b".repeat(64),
  },
];

export { S12 };
