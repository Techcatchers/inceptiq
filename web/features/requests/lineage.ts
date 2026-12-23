// ADR 0015's lineage as pure helpers: which one banner a
// parent CR shows, and how the replaced systems group. The API says who follows and what was
// replaced (`CrOut.followed_by`, `replaced`); nothing here decides either.
import type { FollowedBy, Replaced } from "./lineage-schemas";
import type { Cr } from "./schemas";

export type LineageNotice =
  | { kind: "changing"; by: FollowedBy }
  | { kind: "paused"; by: FollowedBy }
  | { kind: "part"; replaced: Replaced }
  | { kind: "whole"; replaced: Replaced };

/** The parent's one banner: replaced (whole, or in part) first, as it says which contract is in
 * force; else the newest follow-up still open, archived or not; else none. */
export function lineageNotice(cr: Pick<Cr, "followed_by" | "replaced">): LineageNotice | null {
  if (cr.replaced) return { kind: cr.replaced.whole ? "whole" : "part", replaced: cr.replaced };
  const open = cr.followed_by.findLast((f) => f.open);
  if (!open) return null;
  return { kind: open.archived ? "paused" : "changing", by: open };
}

export interface ReplacedBy {
  cr: string;
  version: number;
  /** The systems it replaced, by label, in the API's order. */
  labels: string[];
}

/** The replaced systems grouped by the contract version now in force for them. */
export function replacedBy(replaced: Replaced): ReplacedBy[] {
  const groups = new Map<string, ReplacedBy>();
  for (const s of replaced.systems) {
    const key = `${s.cr}@${String(s.version)}`;
    const group = groups.get(key) ?? { cr: s.cr, version: s.version, labels: [] };
    group.labels.push(s.label);
    groups.set(key, group);
  }
  return [...groups.values()];
}
