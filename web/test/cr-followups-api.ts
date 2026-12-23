// The CR-1042 world's ADR 0008 routes, for test/cr-api.ts: Finance's commission-expense card
// (get_cr_expense) in each of its states, and the owner's reply that reopens the request so LOGIQ
// reads it again (post_cr_message, then get_cr running for two polls). Figures are the engine's,
// from cr1042-followups.json; nothing here adds them up.
import { at, FINGERPRINT, run, SOFIA } from "./cr1042";
import { BEHAVIOUR_RULES, EXPENSE } from "./cr1042-engine";
import { entry } from "./cr1042-tabs";
import type { S } from "./fixtures";

type Reply = { status: number; body?: unknown };

export interface FollowupsWorld {
  user: string;
  /** get_cr_expense: served (the default once decided), 404, one deal refused, or a 503. */
  expense?: "served" | "absent" | "refused" | "fail";
  /** The replies posted in this world, oldest first. */
  replies?: string[];
  /** get_cr polls left while LOGIQ re-reads after the owner's reply; 0 once it has finished. */
  rereading?: number;
}

const SOFIA_LOGIN = "sofia.lindqvist";
const REREAD_POLLS = 2;
/** The statuses an owner's reply reopens (ADR 0008 §1). */
const REOPENS = new Set(["needs_clarification", "awaiting_answers"]);

const REFUSED = "No policy covers 30 Dec 2026";

export function expenseReply(w: FollowupsWorld, decided: boolean): Reply {
  if (w.expense === "fail") return { status: 503, body: { detail: "The engine didn't answer." } };
  if (!decided || w.expense === "absent")
    return { status: 404, body: { detail: "No expense to show yet" } };
  const lines =
    w.expense === "refused"
      ? EXPENSE.lines.map((l, i) =>
          i === EXPENSE.lines.length - 1
            ? { ...l, behaviour: null, error: REFUSED, delta_cents: null }
            : l,
        )
      : EXPENSE.lines;
  const body: S["ExpenseOut"] = {
    ...EXPENSE,
    kind: "engine",
    lines,
    fingerprint: FINGERPRINT,
    baseline: "forecast",
    behaviour_rules: BEHAVIOUR_RULES,
    behaviour_cents: w.expense === "refused" ? null : EXPENSE.behaviour_cents,
    delta_cents: w.expense === "refused" ? null : EXPENSE.delta_cents,
    computed_at: at("10:31"),
  };
  return { status: 200, body };
}

const sofia: S["Actor"] = { kind: "person", id: SOFIA.id, name: SOFIA.display_name, role: null };
const logiq: S["Actor"] = { kind: "agent", id: "agent:LOGIQ@0.3.0", name: "LOGIQ", role: "0.3.0" };

/** post_cr_message: stored as a message; the owner's reply in a reopening status starts a re-read. */
export function messageReply(w: FollowupsWorld, text: string, status: string): Reply {
  w.replies = [...(w.replies ?? []), text];
  if (w.user === SOFIA_LOGIN && REOPENS.has(status) && !w.rereading) w.rereading = REREAD_POLLS;
  return { status: 201, body: replyEntries(w)[0] ?? null };
}

/** get_cr's status and run while LOGIQ re-reads: Reopened, then Understanding, a poll each. */
export function rereadCr(w: FollowupsWorld, base: S["CrOut"]): S["CrOut"] {
  if (!w.rereading) return base;
  const status = w.rereading === REREAD_POLLS ? "reopened" : "understanding";
  return {
    ...base,
    status,
    status_at: at("10:50"),
    run: run({ stage: "understand", state: "running", rereading: true }),
  };
}

/** A get_cr poll: the re-read moves one step on. */
export function rereadTick(w: FollowupsWorld): void {
  if (w.rereading) w.rereading -= 1;
}

/** The replies (newest first, as the route returns the stored one), then the re-read's entries. */
function replyEntries(w: FollowupsWorld): S["Entry"][] {
  return (w.replies ?? []).map((text, i) => entry([20 + i, "10:50", null, text], sofia)).reverse();
}

/** Conversation's extra entries: each reply, the move to Reopened, and LOGIQ's re-read once done. */
export function followupEntries(w: FollowupsWorld): S["Entry"][] {
  if (!w.replies?.length) return [];
  const replies = replyEntries(w).reverse();
  if (w.rereading === undefined) return replies;
  const reopened = entry([30, "10:50", "reopened", "The owner replied"], sofia, {
    type: "status_changed",
  });
  const done =
    w.rereading === 0
      ? [
          entry(
            [
              31,
              "10:51",
              "awaiting_answers",
              "Read the request again with Sofia's reply. Nothing new to ask; still waiting on D4.",
            ],
            logiq,
          ),
        ]
      : [];
  return [...replies, reopened, ...done];
}
