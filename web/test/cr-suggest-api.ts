// Home's suggestions (ADR 0009 §6), mocked for test/cr-api.ts, which both MSW (Vitest) and page.route
// (Playwright) call. The fixture is the approved design's set: synthetic IQ Comp Plan and IQ Forecast
// models, and the team's ERPNext fork. A dismiss hides a row from later reads and its undo shows it
// again, as the backend does; Refresh queues a run, so the next read is preparing.
import type { S } from "./fixtures";

export interface SuggestWorld {
  /** The stored set and the last run's state; none stored when absent. "fail" answers 503. */
  suggestions?: S["SuggestionsOut"] | "fail";
  /** Refresh's answer: 202 (the default), 409 while a run is queued, or a failure. */
  refreshStatus?: number;
  /** Suggestion IDs dismissed so far. */
  dismissed?: string[];
  failDismiss?: boolean;
  failUndo?: boolean;
}

type Reply = { status: number; body?: unknown };

const GENERATED_AT = "2026-11-14T16:21:00Z";
const plan = (parent: string, label: string) => ({ kind: "line_item", label, parent });

export const SUGGESTIONS: S["SuggestionOut"][] = [
  {
    id: "5e1a0001-0000-4000-8000-000000000001",
    text: "Make Comm % follow the policy version in force on the close date, not the booking date.",
    change_type: "logic_change",
    why: "Comm % reads Plan Ver, which is set at booking.",
    touches: [
      plan("IQ Comp Plan", "Plan Ver"),
      plan("IQ Comp Plan", "Comm %"),
      plan("IQ Comp Plan", "Close Date"),
    ],
  },
  {
    id: "5e1a0001-0000-4000-8000-000000000002",
    text: "Net only the customer credits raised in the same payout period out of the commission basis.",
    change_type: "logic_change",
    why: "CM Netted subtracts every credit memo, whatever its period.",
    touches: [
      plan("IQ Comp Plan", "CM Netted"),
      plan("IQ Comp Plan", "Comm Basis"),
      plan("IQ Comp Plan", "Payout Period"),
      {
        kind: "file",
        label: "erpnext/selling/doctype/sales_order/sales_order.py",
        parent: "erpnext",
      },
    ],
  },
  {
    id: "5e1a0001-0000-4000-8000-000000000003",
    text: "Update the Comm % assumption in IQ Forecast so forecast commission expense follows the comp plan's rate.",
    change_type: "config_value",
    why: "IQ Forecast holds its own Comm %.",
    touches: [plan("IQ Forecast", "Comm %"), plan("IQ Forecast", "Comm Expense")],
  },
  {
    id: "5e1a0001-0000-4000-8000-000000000004",
    text: "Calculate sales partner commission on the order amount net of returns.",
    change_type: "logic_change",
    why: "calculate_commission reads the gross amount.",
    touches: [
      { kind: "function", label: "calculate_commission", parent: "selling_controller.py" },
      { kind: "file", label: "erpnext/controllers/selling_controller.py", parent: "erpnext" },
    ],
  },
  {
    id: "5e1a0001-0000-4000-8000-000000000005",
    text: "Add an accelerator to rep payouts that depends on attainment against quota.",
    change_type: "new_capability",
    why: "Comm Paid has no attainment input.",
    touches: [plan("IQ Comp Plan", "Attainment"), plan("IQ Comp Plan", "Comm Paid")],
  },
];

/** `n` suggestions for Show more: the design's five, then copies of them, each with its own ID and
 * its place in the set ("(6 of 15)"), so every row's text is its own. */
export const manySuggestions = (n: number): S["SuggestionOut"][] =>
  Array.from({ length: n }, (_, i) => {
    const base = SUGGESTIONS[i % SUGGESTIONS.length] as S["SuggestionOut"];
    if (i < SUGGESTIONS.length) return base;
    return {
      ...base,
      id: `5e1a0002-0000-4000-8000-${String(i).padStart(12, "0")}`,
      text: `${base.text.slice(0, -1)} (${String(i + 1)} of ${String(n)}).`,
    };
  });

/** A stored set: `over` changes the state or times, `items` the rows. */
export const stored = (over: Partial<S["SuggestionsOut"]> = {}): S["SuggestionsOut"] => ({
  state: "ready",
  generated_at: GENERATED_AT,
  failed_at: null,
  items: SUGGESTIONS,
  ...over,
});

const NONE: S["SuggestionsOut"] = {
  state: "ready",
  generated_at: null,
  failed_at: null,
  items: [],
};
const BASE = /^\/api\/projects\/[^/]+\/suggestions/;

function list(w: SuggestWorld): Reply {
  if (w.suggestions === "fail") return { status: 503, body: { detail: "Database unavailable." } };
  const set = w.suggestions ?? NONE;
  const gone = new Set(w.dismissed);
  return { status: 200, body: { ...set, items: set.items.filter((s) => !gone.has(s.id)) } };
}

function refresh(w: SuggestWorld): Reply {
  const status = w.refreshStatus ?? 202;
  if (status >= 400 && status !== 409) return { status, body: { detail: "The queue is down." } };
  if (w.suggestions !== "fail") w.suggestions = { ...(w.suggestions ?? NONE), state: "preparing" };
  return status === 409 ? { status, body: { detail: "A run is already queued." } } : { status };
}

function dismiss(w: SuggestWorld, id: string, undo: boolean): Reply {
  if (undo ? w.failUndo : w.failDismiss) return { status: 503, body: { detail: "Try again." } };
  const rest = (w.dismissed ?? []).filter((d) => d !== id);
  w.dismissed = undo ? rest : [...rest, id];
  return { status: 204 };
}

/** The reply for a suggestions route, or null when the path isn't one. */
export function suggestReply(w: SuggestWorld, method: string, path: string): Reply | null {
  if (!BASE.test(path)) return null;
  const sid = /\/suggestions\/([^/]+)\/dismiss$/.exec(path)?.[1];
  if (method === "GET" && path.endsWith("/suggestions")) return list(w);
  if (method === "POST" && path.endsWith("/suggestions/refresh")) return refresh(w);
  if (sid && (method === "POST" || method === "DELETE"))
    return dismiss(w, sid, method === "DELETE");
  return null;
}
