// CR-1061's change flow, pinned with the contract, in the shape ADR 0012 §3c's G9 note gives. A new
// node the run never computed today reads the API's "Not computed" (core/cr/flow.py).
// Only the `withFlow` world sends it; the others send `flow: null`. Synthetic only.
import type { S } from "./fixtures";

export type ContractFlow = NonNullable<S["ContractOut"]["flow"]>;

/** As written below: a node may leave out `object` and `shape`, which `FLOW` fills as null. */
interface RawFlow {
  flow: {
    nodes: {
      id: string;
      label: string;
      kind: "request" | "data" | "logic" | "output";
      system_id: string | null;
      system: string;
      object?: string | null;
      shape?: string | null;
      column: number;
      row: number;
      change: "new" | "changed" | null;
    }[];
    edges: { from: string; to: string; new: boolean }[];
    steps: { scenario: string; steps: { node: string; today: string; after: string }[] }[];
  };
}

const ERP = "erp";
const DB = "db";
const ANA = "ana";

const RAW: RawFlow["flow"] = {
  nodes: [
    {
      id: "req",
      system_id: null,
      system: "Jira",
      label: "The request",
      object: "REQ-12",
      kind: "request",
      column: 1,
      change: null,
      row: 1,
    },
    {
      id: "inv",
      system: "ERPNext database",
      system_id: DB,
      label: "Earlier orders",
      object: "tabSales Invoice",
      shape: "customer, status, is_return",
      kind: "data",
      column: 1,
      change: null,
      row: 2,
    },
    {
      id: "rule",
      system: "ERPNext · pricing_rule.py",
      system_id: ERP,
      label: "Discount rule",
      object: "apply_price_discount_rule",
      kind: "logic",
      column: 2,
      change: "changed",
      row: 2,
    },
    {
      id: "tier",
      system: "ERPNext database",
      system_id: DB,
      label: "Loyalty status",
      object: "loyalty_tier",
      shape: "customer, tier, since",
      kind: "data",
      column: 2,
      change: "new",
      row: 3,
    },
    {
      id: "elig",
      system: "IQ Revenue Plan",
      system_id: ANA,
      label: "Loyalty eligible?",
      object: "Loyalty Eligible?",
      shape: "Boolean, by Customer",
      kind: "logic",
      column: 3,
      change: "new",
      row: 3,
    },
    {
      id: "net",
      system: "IQ Revenue Plan · REV01",
      system_id: ANA,
      label: "Net price",
      object: "Net Price",
      kind: "logic",
      column: 3,
      change: "changed",
      row: 2,
    },
    {
      id: "odisc",
      system_id: null,
      system: "What changes · ERPNext",
      label: "Discount on the order",
      kind: "output",
      column: 4,
      change: null,
      row: 1,
    },
    {
      id: "onet",
      system_id: null,
      system: "What changes · the plan",
      label: "Net price in the plan",
      kind: "output",
      column: 4,
      change: null,
      row: 2,
    },
  ],
  edges: [
    { from: "req", to: "rule", new: true },
    { from: "req", to: "net", new: true },
    { from: "inv", to: "rule", new: true },
    { from: "rule", to: "tier", new: true },
    { from: "tier", to: "elig", new: true },
    { from: "elig", to: "net", new: true },
    { from: "rule", to: "odisc", new: false },
    { from: "net", to: "onet", new: false },
  ],
  steps: [
    {
      scenario: "S5",
      steps: [
        { node: "req", today: "Not in force yet", after: "5% off, at most $500.00 per order" },
        {
          node: "inv",
          today: "2 earlier paid, 0 returned; not read",
          after: "2 earlier paid, 0 returned",
        },
        {
          node: "rule",
          today: "No loyalty rule: $0.00 off",
          after: "$10,000.00 × 5% = $500.00, exactly the cap",
        },
        { node: "tier", today: "Not computed", after: "tier = repeat (proposed · generated)" },
        { node: "elig", today: "Not computed", after: "Yes (proposed · generated)" },
        { node: "net", today: "$10,000.00", after: "$10,000.00 − $500.00 = $9,500.00" },
        { node: "odisc", today: "$0.00", after: "$500.00" },
        { node: "onet", today: "$10,000.00", after: "$9,500.00" },
      ],
    },
    {
      scenario: "S2",
      steps: [
        { node: "req", today: "Not in force yet", after: "5% off, at most $500.00 per order" },
        {
          node: "rule",
          today: "No loyalty rule: $0.00 off",
          after: "Not a repeat customer: $0.00 off",
        },
        { node: "odisc", today: "$0.00", after: "$0.00" },
      ],
    },
  ],
};

const ERP_FILE = "erpnext/accounts/doctype/pricing_rule/pricing_rule.py";
const ERP_REF = `${ERP_FILE}#apply_price_discount_rule`;

type Row = S["PathRow"];
const row = (o: Pick<Row, "name" | "today" | "after"> & Partial<Row>): Row => ({
  ref: null,
  file: ERP_FILE,
  lines: null,
  depth: 0,
  called_at: [],
  changed_at: [],
  takes: [],
  defined: true,
  reads: [],
  rule_steps: { today: [], after: [] },
  ...o,
});

/** The code path (API need 4, core/cr/flow_path.py): ERPNext's discount rule in call order, the
 * new step its draft calls, and the plan's Net Price with its formula. */
const PATHS: S["SystemPath"][] = [
  {
    system_id: ERP,
    label: "ERPNext",
    kind: "code",
    commit: "a41c9e2",
    today: [{ text: "Applies the best-matching pricing rule's discount.", decisions: [] }],
    after: [
      {
        text: "Takes 5% off the order for a customer with at least one earlier paid order, at most $500 per order.",
        decisions: ["D1", "D2"],
        cites: [{ ref: ERP_REF, lines: [413, 414] }],
      },
    ],
    rows: [
      row({
        ref: ERP_REF,
        name: "apply_price_discount_rule",
        lines: [412, 447],
        today: "entry",
        after: "changed",
        changed_at: [415, 416, 417],
        takes: ["args.customer"],
        rule_steps: { today: [1], after: [1] },
      }),
      row({
        name: "is_repeat_customer",
        depth: 1,
        today: "absent",
        after: "new",
        defined: false,
        called_at: [415],
        reads: ["loyalty_tier.customer"],
        rule_steps: { today: [], after: [1] },
      }),
      row({
        ref: `${ERP_FILE}#get_pricing_rule_for_item`,
        name: "get_pricing_rule_for_item",
        depth: 1,
        lines: [298, 340],
        today: "called",
        after: "same",
        called_at: [430],
        rule_steps: { today: [1], after: [] },
      }),
    ],
    lands: { ref: ERP_REF, name: "apply_price_discount_rule", file: ERP_FILE, at: [415, 417] },
    reads: ["loyalty_tier.customer"],
  },
  {
    system_id: ANA,
    label: "IQ Revenue Plan",
    kind: "planning",
    commit: "14:33",
    today: [{ text: "Net Price is the gross price minus the volume discount." }],
    after: [{ text: "Also takes off the same loyalty discount.", decisions: ["D1", "D3"] }],
    rows: [
      row({
        ref: "REV01.Net Price",
        name: "Net Price",
        file: null,
        today: "entry",
        after: "changed",
        rule_steps: { today: [1], after: [1] },
        formula_today: "Gross Price - Volume Discount",
        formula_after:
          "Gross Price - Volume Discount - IF 'Loyalty Eligible?' THEN MIN(Gross Price * 'Loyalty Rate', 'Loyalty Cap') ELSE 0",
      }),
      row({
        name: "Loyalty Eligible?",
        file: null,
        depth: 1,
        today: "absent",
        after: "new",
        rule_steps: { today: [], after: [1] },
      }),
    ],
    lands: { ref: "REV01.Net Price", name: "Net Price", file: null, at: [] },
    reads: [],
  },
];

const step = (n: number, label: string, value: string) => ({
  step: n,
  label,
  node: label,
  value,
  uses: [],
});

/** Trace one scenario (API need 5): each step's value as the sandbox gave it. S11's plan cell
 * didn't run, so it has ERPNext's trace only. */
const TRACE: S["FlowTrace"][] = [
  {
    scenario: "S5",
    system_id: ERP,
    today: [step(1, "pricing rule discount", "$0.00")],
    after: [
      step(1, "earlier paid orders", "2"),
      step(2, "repeat customer", "Yes"),
      step(3, "loyalty discount", "$500.00"),
    ],
    outputs: [
      { name: "discount", today: "$0.00", after: "$500.00" },
      { name: "net_total", today: "$10,000.00", after: "$9,500.00" },
    ],
  },
  {
    scenario: "S5",
    system_id: ANA,
    today: [step(1, "net price", "$10,000.00")],
    after: [step(1, "loyalty eligible", "Yes"), step(2, "net price", "$9,500.00")],
    outputs: [{ name: "net_price", today: "$10,000.00", after: "$9,500.00" }],
  },
  {
    scenario: "S11",
    system_id: ERP,
    today: [step(1, "pricing rule discount", "€0.00")],
    after: [step(1, "repeat customer", "Yes"), step(2, "loyalty discount", "Not set")],
    outputs: [{ name: "discount", today: "€0.00", after: "Not set" }],
  },
];

export const FLOW: ContractFlow = {
  ...RAW,
  nodes: RAW.nodes.map((n) => ({ ...n, object: n.object ?? null, shape: n.shape ?? null })),
  paths: PATHS,
  trace: TRACE,
};
