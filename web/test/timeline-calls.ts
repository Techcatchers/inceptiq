// One call's input and output for the call dialog (test/cr-steps-api.ts), by the scenes' call IDs,
// in the API's shapes (`CallDetail`; the output is the JSON stored for the purpose): SIM-0053's
// frame, cases, logic and evaluation, a refused frame and a failed logic call; LOGIQ's read, title
// and link (an outline); and SIM-0047's and the first link's, from before outputs were recorded.
import type { CallDetail } from "@/features/requests/call-detail";
import { CR_TEXT } from "./cr1042";

type Info = CallDetail["call"];

const info = (c: Partial<Info> & Pick<Info, "alias" | "purpose">): Info => ({
  id: "c",
  agent: "PROTOLAB",
  version: "0.7.0",
  run: null,
  started_at: "2026-11-24T21:55:15Z",
  ended_at: "2026-11-24T22:00:28Z",
  timed: true,
  tries: 1,
  refusals: 0,
  outcome: "ok",
  error_kind: null,
  prompt_hash: "3f2a9c1be0d4",
  tokens_in: 18_400,
  tokens_out: 6_200,
  cost_microusd: 312_000,
  ...c,
});

const INPUT: CallDetail["input"] = {
  request: CR_TEXT,
  edited_since: false,
  replies: 2,
  decisions: [{ label: "D4", param: "commission_rate", value: "0.08" }],
  params: [
    { name: "commission_rate", value: "0.08", source: { request: "8% commission" } },
    { name: "credit_window_days", value: 90, source: { cite: "credits.py", lines: [41, 44] } },
  ],
  frame_of: "SIM-0053",
  systems: [{ id: "sys-erp", label: "ERPNext fork", kind: "code", commit: "a1b2c3d4e5f6a7b8" }],
  slices: [
    {
      ref: "erp:pricing_rule.py#apply_price_discount_rule",
      system: "sys-erp",
      path: "erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
      start_line: 412,
    },
  ],
  records: 24,
  cases: [{ id: "R2-01", title: "A deal with a credit before the payout" }],
};

const DRAFT = [
  "--- a/erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
  "+++ b/erpnext/accounts/doctype/pricing_rule/pricing_rule.py",
  "@@ -412,3 +412,4 @@ def apply_price_discount_rule(pricing_rule, item_details, args):",
  " def apply_price_discount_rule(pricing_rule, item_details, args):",
  "         item_details.discount_percentage = pricing_rule.discount_percentage",
  "+        item_details.net_of_credits = True",
  "     return item_details",
  "",
].join("\n");

const side = (score: number, reason: string) => ({ score, reasons: [reason] });
const scenario = (id: string, kind: string, title: string) => ({
  id,
  kind,
  title,
  record_id: `r-${id}`,
  exercises: [],
});

const OUTPUT: Record<string, unknown> = {
  frame: {
    record_schema: {},
    params: [
      { name: "commission_rate", value: "0.08", source: { decision: "D4" } },
      { name: "rounding", value: "half_up", source: { assumed: ["half_up", "half_even"] } },
      {
        name: "fallback_page_lookup",
        value: "Keep Google Custom Search only to find pages for the scraping fallback",
        source: { decision: "D5" },
      },
    ],
    outputs: [{ name: "payout", type: "money", unit: "USD" }],
    records: [],
    scenarios: [
      scenario("S-01", "normal", "A closed deal with no credit"),
      scenario("S-02", "boundary", "A closed deal with a credit before the payout"),
    ],
  },
  cases: {
    records: [{}],
    scenarios: [
      scenario("R2-01", "normal", "A deal with a credit before the payout"),
      scenario("R2-02", "exception", "A deal with a credit after the payout"),
    ],
  },
  logic: {
    ok: true,
    logic: [
      {
        system: "ERPNext fork",
        as_is: { code: "def run(record, params):\n    return record", cites: [] },
        to_be: {
          code: "def run(record, params):\n    net = record['amount'] - record['credits']\n    return net * params['commission_rate']",
          cites: [
            { ref: "erpnext/accounts/doctype/pricing_rule/pricing_rule.py", lines: [412, 415] },
          ],
        },
        change: { needed: true, why: "The rate applies to the net amount." },
        draft: { kind: "code", target_ref: "pricing_rule.py", text: DRAFT },
        today: [{ text: "Pays commission on the gross amount" }],
        after: [{ text: "Pays commission on the amount net of credits" }],
      },
    ],
  },
  evaluate: {
    systems: [
      {
        system: "ERPNext fork",
        sections: [
          {
            section: "logic",
            a: side(4, "Nets the credit before the rate."),
            b: side(3, "Nets it after."),
            pick: "a",
          },
          {
            section: "edge_cases",
            a: side(3, "Covers the boundary."),
            b: side(3, "Covers it too."),
            pick: "tie",
          },
        ],
      },
    ],
    coverage: [],
    overall: { pick: "a", reasons: ["Both runs net the credit before the rate."] },
  },
  read: {
    text: CR_TEXT,
    understood: "Commission is 8% of the deal net of credits.",
    questions: [
      { id: "q1", label: "D4", text: "Is the 8% on the deal's amount before or after credits?" },
    ],
  },
  title: { title: "Commission net of credits" },
  link: { state: "linked", systems: [{ object: "erpnext", areas: [{ label: "Pricing rules" }] }] },
};

const ALIAS: Record<string, string> = {
  frame: "crosscheck",
  cases: "crosscheck",
  evaluate: "evaluator",
  title: "fast",
  link: "fast",
};

const LOGIQ = new Set(["read", "title", "link"]);

const ok = (purpose: string, run: number | null, over: Partial<Info> = {}): CallDetail => ({
  call: info({ alias: ALIAS[purpose] ?? "workhorse", purpose, run, ...over }),
  simulation_id: LOGIQ.has(purpose) ? null : "SIM-0053",
  // LOGIQ's calls carry no decisions, params, frame, records or cases; its read holds the replies.
  input: LOGIQ.has(purpose)
    ? {
        ...INPUT,
        replies: purpose === "read" ? 1 : null,
        decisions: [],
        params: null,
        frame_of: null,
        records: null,
        cases: null,
      }
    : INPUT,
  output: OUTPUT[purpose] ?? null,
  missing: null,
  refused: null,
});

const missing = (base: CallDetail, why: NonNullable<CallDetail["missing"]>): CallDetail => ({
  ...base,
  output: null,
  missing: why,
});

const CALLS: Record<string, CallDetail> = {
  "c53-2": ok("frame", 1),
  "c53-3": ok("logic", 1),
  "c53-5": ok("cases", 2, { tries: 3 }),
  "c53-6": ok("evaluate", null),
  "c53-7": ok("evaluate", null),
  "c53-1": {
    ...missing(
      ok("frame", 1, { alias: "workhorse", outcome: "schema_invalid", refusals: 2 }),
      "refused",
    ),
    // The same check failed on both replies (CR-1073's Linker did): the last reply was refused too.
    refused: [
      "The param rounding cites no line of the slice.",
      "The param rounding cites no line of the slice.",
    ],
  },
  "c54-3": missing(
    ok("logic", 1, { outcome: "error", error_kind: "model_auth", tokens_out: 0, cost_microusd: 0 }),
    "failed",
  ),
  "c53-4": {
    ...ok("logic", 1),
    input: { ...INPUT, frame_of: "SIM-0052", records: 0 },
  },
  "c-read": ok("read", null, { agent: "LOGIQ" }),
  "c-title": ok("title", null, { agent: "LOGIQ.titler" }),
  // A Linker call whose first reply our checks refused, then asked again (LOGIQ's refusals).
  "c-link2": {
    ...ok("link", null, { agent: "LOGIQ.linker", refusals: 1 }),
    refused: ["The area Pricing rules names no function the code index holds."],
  },
};

/** A call by its ID; SIM-0047's (`c47-*`) and the first link's weren't recorded; null for another. */
export function callDetail(run: string): CallDetail | null {
  if (run.startsWith("c47-") || run === "c-link")
    return missing(ok("link", null, { timed: false, prompt_hash: null }), "not_recorded");
  return CALLS[run] ?? (run.startsWith("run-") ? ok("logic", 1) : null);
}
