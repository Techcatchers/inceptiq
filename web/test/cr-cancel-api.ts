// The CR-1042 world's ADR 0008 §6 routes, for test/cr-api.ts: Stop LOGIQ (cancel_cr), Edit request and
// Run again as written (edit_cr), and get_cr's run with its timer start, who stopped or edited it, the
// edit lock and the caller's flags. Only the requirement owner (Sofia) steers; the backend decides the
// flags and the web only reads them, so these mocks decide them too.
import { at, run, SOFIA } from "./cr1042";
import { entry } from "./cr1042-tabs";
import type { S } from "./fixtures";

type Reply = { status: number; body?: unknown };

/** A reply that never comes: MSW and page.route leave the request pending (still stopping). */
export const HELD = -1;

export interface CancelWorld {
  user: string;
  /** LOGIQ's run, over the stage's: running on a stage, stopped by Sofia, or failed. */
  logiq?: "understand" | "explore" | "cancelled" | "failed";
  /** The stage the run was on when it stopped or failed (understand by default). */
  stoppedStage?: "understand" | "explore";
  /** The request in full, when it's longer than CR-1042's one sentence. */
  text?: string;
  /** Approvals have been requested: the request is read-only (edit_locked_at). */
  locked?: boolean;
  /** When the run started; set on the first read (42 s before), so the timer reads 0:42. */
  startedAt?: string;
  cancelledAt?: string;
  /** cancel_cr doesn't answer: the job is still stopping (the backend waits up to 5 s). */
  holdCancel?: boolean;
  /** Waiting on answers with no run open (the stage's rows 9 and 9b): the owner may edit, and an
   * unchanged text is a 409. */
  waiting?: boolean;
  /** edit_cr answers with this status; 0 is a network failure. */
  failEdit?: number;
  /** Every edit, oldest first: the earlier text and when. */
  edits?: { from: string; at: string }[];
}

const SOFIA_LOGIN = "sofia.lindqvist";
const LOCKED_AT = at("10:41");
const mine = (w: CancelWorld) => w.user === SOFIA_LOGIN;
const now = () => new Date().toISOString();

/** intake.title_of: the first sentence, without its full stop, at most 120 characters. */
const titleOf = (text: string) =>
  (text.trim().split(/(?<=[.!?])\s/)[0] ?? "").replace(/\.$/, "").slice(0, 120);

function started(w: CancelWorld): string {
  w.startedAt ??= new Date(Date.now() - 42_000).toISOString();
  return w.startedAt;
}

type Shown = Pick<S["CrOut"], "status" | "run"> & Partial<Pick<S["CrOut"], "status_at">>;

/** The status and run while LOGIQ runs, after it failed, and after Sofia stopped it. */
function shown(w: CancelWorld, rest: Partial<S["Run"]>): Shown {
  const stage = w.logiq === "explore" ? "explore" : (w.stoppedStage ?? "understand");
  const status = stage === "explore" ? "exploring" : "understanding";
  if (w.logiq === "understand" || w.logiq === "explore")
    return {
      status,
      run: run({
        ...rest,
        stage,
        state: "running",
        started_at: started(w),
        can_cancel: mine(w),
      }),
    };
  const can_edit = mine(w) && !w.locked;
  if (w.logiq === "failed")
    return {
      status,
      run: run({ ...rest, stage, state: "failed", error_kind: "provider_timeout", can_edit }),
    };
  const at = w.cancelledAt ?? now();
  return {
    status: "on_hold",
    status_at: at,
    run: run({
      ...rest,
      stage,
      state: "cancelled",
      error_kind: "cancelled_by_user",
      started_at: started(w),
      cancelled: { by: SOFIA, at },
      can_edit,
      can_run_again: mine(w),
    }),
  };
}

/** get_cr with the run's §6 fields, the text and title, and the status a cancel or edit leaves. */
export function cancelCr(w: CancelWorld, base: S["CrOut"]): S["CrOut"] {
  const last = w.edits?.at(-1);
  const rest = {
    edit_locked_at: w.locked ? LOCKED_AT : null,
    edited: last ? { by: SOFIA, at: last.at } : null,
  };
  const words = { text: w.text ?? base.text, title: w.text ? titleOf(w.text) : base.title };
  if (w.waiting && !w.logiq)
    return {
      ...base,
      ...words,
      status: "awaiting_answers",
      run: { ...base.run, ...rest, can_edit: mine(w) && !w.locked },
    };
  if (!w.logiq) return { ...base, ...words, run: { ...base.run, ...rest } };
  return { ...base, ...words, ...shown(w, rest) };
}

/** cancel_cr: 403 unless Sofia, 409 unless LOGIQ runs; once the job has stopped, 200 with the CR
 * on hold (`read` serves it as get_cr would). */
export function cancelReply(w: CancelWorld, read: () => S["CrOut"]): Reply {
  if (!mine(w))
    return { status: 403, body: { detail: "Only Sofia Lindqvist or an admin can stop LOGIQ." } };
  if (w.logiq !== "understand" && w.logiq !== "explore")
    return { status: 409, body: { detail: "Nothing is running" } };
  if (w.holdCancel) return { status: HELD };
  w.stoppedStage = w.logiq;
  w.logiq = "cancelled";
  w.cancelledAt = now();
  return { status: 200, body: read() };
}

/** edit_cr's 409s on the run's state: while waiting, an unchanged text; otherwise anything but a
 * stopped or failed run. */
function editRefused(w: CancelWorld, same: boolean): Reply | null {
  const waiting = w.waiting && !w.logiq;
  if (waiting && same)
    return {
      status: 409,
      body: { detail: "The request reads the same: change it, or reply instead" },
    };
  if (!waiting && w.logiq !== "cancelled" && w.logiq !== "failed")
    return { status: 409, body: { detail: "The request can be edited after a cancel." } };
  return null;
}

/** edit_cr: the same text is Run again as written; a changed one is an edit, refused once locked. */
export function editReply(w: CancelWorld, base: S["CrOut"], text: string): Reply {
  if (!mine(w))
    return {
      status: 403,
      body: { detail: "Only Sofia Lindqvist or an admin can edit this request." },
    };
  if (w.failEdit !== undefined) return { status: w.failEdit, body: { detail: "Not saved." } };
  const from = w.text ?? base.text;
  const refused = editRefused(w, text.trim() === from.trim());
  if (refused) return refused;
  w.waiting = false;
  if (text.trim() !== from.trim()) {
    if (w.locked)
      return {
        status: 409,
        body: {
          detail: "Read-only since approvals were requested. Raise a new request to change it",
        },
      };
    w.edits = [...(w.edits ?? []), { from, at: now() }];
    w.text = text.trim();
  }
  w.logiq = "understand";
  w.startedAt = now();
  return { status: 202, body: { id: "CR-1042", status: "reopened" } };
}

const sofia: S["Actor"] = { kind: "person", id: SOFIA.id, name: SOFIA.display_name, role: null };
const clock = (iso: string) => iso.slice(11, 16);

/** Conversation's extra entries: the cancel, and each edit with the earlier text. */
export function cancelEntries(w: CancelWorld): S["Entry"][] {
  const list: S["Entry"][] = [];
  if (w.cancelledAt)
    list.push(entry([40, clock(w.cancelledAt), "on_hold", ""], sofia, { type: "run_cancelled" }));
  (w.edits ?? []).forEach((e, i) => {
    list.push(entry([41 + i, clock(e.at), "reopened", e.from], sofia, { type: "edited" }));
  });
  return list.map((e) => ({ ...e, at: e.at.replace("2026-11-13", "2026-11-14") }));
}

/** Timeline's extra events, newest first, as the backend writes them: the cancel or the edit, then
 * its own status change (to on hold, or reopened). */
export function cancelEvents(w: CancelWorld): S["EventOut"][] {
  const event = (
    [id, type, when]: [number, S["EventType"], string],
    move: Pick<S["EventOut"], "reason" | "to_status"> = { reason: null, to_status: null },
  ): S["EventOut"] => ({
    id,
    type,
    at: when,
    actor: sofia,
    evidence: [],
    from_status: null,
    roles: null,
    department: null,
    person: null,
    question_label: null,
    version: null,
    ...move,
  });
  const list: S["EventOut"][] = [];
  if (w.cancelledAt)
    list.push(
      event([40, "run_cancelled", w.cancelledAt]),
      event([41, "status_changed", w.cancelledAt], {
        reason: "Cancelled by Sofia Lindqvist",
        to_status: "on_hold",
      }),
    );
  (w.edits ?? []).forEach((e, i) =>
    list.push(
      event([50 + 2 * i, "edited", e.at]),
      event([51 + 2 * i, "status_changed", e.at], {
        reason: "The request was edited",
        to_status: "reopened",
      }),
    ),
  );
  return list.reverse();
}
