// The CR header's run (ADR 0008 §6), as pure helpers: the stage timer's elapsed time, when the
// request panel is left out, and what a failed stop or save says. The rules of who may stop, edit or
// run again are the API's flags (`can_cancel`, `can_edit`, `can_run_again`); nothing here re-derives
// them. The one display rule is the lock line's: owner or admin only.
import { ApiError, messageOf } from "@/lib/api/client";
import type { Cr, Entry } from "./schemas";

/** The request's limits, as CrIn validates them (1–10,000 characters after trimming). */
const REQUEST_MAX = 10_000;

const pad = (n: number) => String(n).padStart(2, "0");

/** "0:42", "3:15", then "1:02:09" past an hour. */
export function formatElapsed(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${String(h)}:${pad(m)}:${pad(s % 60)}` : `${String(m)}:${pad(s % 60)}`;
}

/** Whole seconds from `from` to `to`. `# Note:` the browser's clock against the server's time,
 * clamped at zero when the browser runs behind. */
export function secondsBetween(from: string, to: string | number): number {
  return Math.max(0, Math.floor((new Date(to).getTime() - new Date(from).getTime()) / 1000));
}

/** The request panel is left out when the title already is the whole request. */
export const showsRequest = (cr: Pick<Cr, "text" | "title">) =>
  cr.text.trim().replace(/\.$/, "") !== cr.title;

/** The lock line shows to the owner and admins only; everyone else just sees the state. */
export const showsLock = (cr: Cr, me: string | null, admin: boolean) =>
  Boolean(cr.run.edit_locked_at) && (admin || me === cr.owner.id);

/** Why a draft can't be saved yet, or null. */
export function draftError(text: string): string | null {
  const length = text.trim().length;
  if (length === 0) return "Write the request before saving.";
  if (length > REQUEST_MAX)
    return `Keep the request to ${REQUEST_MAX.toLocaleString("en-GB")} characters; it's ${length.toLocaleString("en-GB")}.`;
  return null;
}

/** What a failed save says. The text is always kept. */
export function saveError(error: unknown, owner: string): string {
  if (!(error instanceof ApiError))
    return "Not saved: INCEPTIQ couldn't be reached. Your text is still here, so try again.";
  if (error.status === 403) return `Only ${owner} or an admin can edit this request.`;
  // edit_cr's 409 while waiting on clarification, when the text is unchanged.
  if (error.status === 409 && error.message.startsWith("The request reads the same"))
    return "Not saved: the request reads the same. Change it, or reply instead.";
  return `Not saved: ${messageOf(error)}`;
}

/** What a failed stop says (the CR is read again either way). */
export function stopError(error: unknown): string {
  if (error instanceof ApiError && error.status === 409) return "LOGIQ had already finished.";
  if (error instanceof ApiError && error.status === 403) return messageOf(error);
  return `LOGIQ didn't stop: ${messageOf(error)}`;
}

/** The cancelled card's title: what LOGIQ was reading when it stopped. */
export const stoppedTitle = (stage: Cr["run"]["stage"]) =>
  stage === "explore" ? "LOGIQ stopped reading the code" : "LOGIQ stopped";

/** Who stopped it ("you" or their name), when, and the tail after the time: how long it ran
 * (", after 0:58"), and, for whoever can restart it, whether LOGIQ had asked anything yet. */
export function stoppedBy(
  cr: Cr,
  me: string | null,
): { by: string; at: string; tail: string } | null {
  const { cancelled, started_at: start, stage, can_edit, can_run_again } = cr.run;
  if (!cancelled) return null;
  const after = start ? `, after ${formatElapsed(secondsBetween(start, cancelled.at))}` : "";
  const early = (can_edit || can_run_again) && stage === "understand" && cr.counts.questions === 0;
  return {
    by: cancelled.by.id === me ? "you" : cancelled.by.display_name,
    at: cancelled.at,
    tail: `${after}${early ? ", before LOGIQ asked anything" : ""}`,
  };
}

/** What the cancelled card says after who and when: what's kept, and the way back. */
export function stoppedNext(cr: Cr, owner: string): string {
  const { can_edit: edit, can_run_again: again, stage } = cr.run;
  const code = stage === "explore";
  if (!edit && !again)
    return code
      ? `Impact shows what was read before it stopped. It runs again when ${owner} runs it.`
      : `It runs again when ${owner} edits the request or runs it as written. Nothing is waiting for you.`;
  const kept = code
    ? "The repos synced so far are kept, and nothing more is spent."
    : "Nothing more is spent, and the work so far is kept.";
  return edit
    ? `${kept} Edit request or Run again as written, at the top, starts it again.`
    : `${kept} The request is read-only now that approvals were requested: Run again as written, at the top, starts it again.`;
}

/** A Conversation entry's first line, and an edit's earlier text (kept behind Show more). */
export function entryParts(entry: Entry): { lead: string; earlier: string } {
  if (entry.type === "run_cancelled")
    return { lead: `Cancelled by ${entry.actor.name}`, earlier: "" };
  if (entry.type === "edited")
    return { lead: `Request edited by ${entry.actor.name}`, earlier: entry.text };
  return { lead: entry.text, earlier: "" };
}
