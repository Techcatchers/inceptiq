// Home suggestions (ADR 0009 §7), the pure parts: the change-type labels, how a cited entry reads, the
// row's description, and where focus goes when a dismissed row's Undo window closes.
import { formatClock } from "@/lib/dates";
import type { Suggestions, Touch } from "./suggest-schemas";

export const CHANGE_TYPE_LABEL = {
  config_value: "Config value",
  logic_change: "Policy rule",
  new_capability: "New capability",
} as const;
export type ChangeType = keyof typeof CHANGE_TYPE_LABEL;

/** A touch's shape on screen: a planning entry (model, module, line item), a file or a function. */
export function touchKind(kind: string): "planning" | "file" | "function" {
  return kind === "file" || kind === "function" ? kind : "planning";
}

/** "IQ Comp Plan · CM Netted": the full text, for the entry's title and the row's description. */
export const touchText = (t: Touch) => (t.parent ? `${t.parent} · ${t.label}` : t.label);

/** "Policy rule. Touches IQ Comp Plan · CM Netted, IQ Comp Plan · Comm Basis." */
export function rowDescription(tag: string, touches: Touch[]): string {
  return touches.length ? `${tag}. Touches ${touches.map(touchText).join(", ")}.` : `${tag}.`;
}

/** The row to focus once `id` leaves the list: the next one still offered, else the one before. */
export function neighbour(order: string[], id: string, offered: (id: string) => boolean) {
  const at = order.indexOf(id);
  const after = order.slice(at + 1).find(offered);
  return after ?? order.slice(0, Math.max(at, 0)).reverse().find(offered) ?? null;
}

export type SuggestionsView = "none" | "loading" | "preparing" | "list" | "empty";

function stored(data: Suggestions | undefined, listed: boolean, canEdit: boolean) {
  if (!data) return "none";
  if (listed) return "list";
  return canEdit ? "empty" : "none";
}

/** What Home shows (ADR 0009 §7). Never examples that aren't drawn from the project's systems.
 * The list, or the quiet line once every one was dismissed; an admin or editor
 * with nothing stored gets the empty section, to prepare some; otherwise nothing (on an error, or for
 * a viewer). With no requests, the skeleton too, while it loads or a first run prepares. */
export function suggestionsView({
  data,
  pending,
  shown,
  noneLeft,
  hasRequests,
  canEdit,
}: {
  /** Undefined while the GET is pending, or after it failed. */
  data: Suggestions | undefined;
  pending: boolean;
  shown: number;
  noneLeft: boolean;
  hasRequests: boolean;
  canEdit: boolean;
}): SuggestionsView {
  const listed = shown > 0 || noneLeft;
  if (!hasRequests && !listed) {
    if (!data && pending) return "loading";
    if (data?.state === "preparing") return "preparing";
  }
  return stored(data, listed, canEdit);
}

export const PREPARING = "Preparing suggestions from your data…";
const BUSY = "Preparing new suggestions from your data… These stay until the new ones are ready.";
const NONE_LEFT = "No suggestions left. New ones come after the next sync that changes your data.";
const NOT_YET = "No suggestions yet. Refresh to prepare some from your connected systems.";
const EMPTY_FAILED =
  "Suggestions from your data couldn't be prepared this time. You can try again.";

/** The list's one quiet note, most pressing first: a row's own failure, a refresh that didn't start,
 * a run in progress, the last run failing (the earlier set kept), then nothing left. `empty` (none
 * stored, the section shown to prepare some) says none yet, or that the last run failed. */
export function suggestionsNote(
  data: Suggestions,
  {
    rowNote,
    refreshError,
    busy,
    noneLeft,
    empty = false,
  }: {
    rowNote: string | null;
    refreshError: string | null;
    busy: boolean;
    noneLeft: boolean;
    empty?: boolean;
  },
): string | null {
  if (rowNote) return rowNote;
  if (refreshError) return `The refresh didn't start. ${refreshError}`;
  if (busy) return empty ? PREPARING : BUSY;
  if (empty) return data.state === "failed" ? EMPTY_FAILED : NOT_YET;
  if (data.state === "failed" && data.failed_at && data.generated_at)
    return `The refresh at ${formatClock(data.failed_at)} didn't finish, so these are still the ones from ${formatClock(data.generated_at)}.`;
  return noneLeft ? NONE_LEFT : null;
}
