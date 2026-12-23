// The bell's pure rules:
// questions (get_inbox) and notices (get_notices) grouped by their CR, the newest activity first,
// questions before notices inside a group. The number counts questions only; an unseen notice shows
// a dot only while nothing is waiting, and the trigger's name says it either way.
import type { NoticeItem } from "@/features/requests/notice-schemas";
import type { InboxItem } from "@/features/requests/schemas";

/** Every bell row's grid (Core principle 1): the text, then a fixed track for Dismiss, empty on a
 * question, so every time lines up at one x. */
export const BELL_ROW = "grid grid-cols-[minmax(0,1fr)_1.75rem] items-start gap-x-2";

export type BellGroupOf = {
  cr: string;
  title: string;
  questions: InboxItem[];
  /** Newest first, as the API sends them. */
  notices: NoticeItem[];
};

const askedAt = (q: InboxItem) => Date.parse(q.question.asked_at ?? q.raised_at);

function latest(g: BellGroupOf): number {
  return Math.max(...g.questions.map(askedAt), ...g.notices.map((n) => Date.parse(n.notice.at)));
}

/** One group per CR, by its newest question or notice; ties keep the API's order. */
export function bellGroups(questions: InboxItem[], notices: NoticeItem[]): BellGroupOf[] {
  const groups = new Map<string, BellGroupOf>();
  const of = (cr: string, title: string) => {
    const group = groups.get(cr) ?? { cr, title, questions: [], notices: [] };
    groups.set(cr, group);
    return group;
  };
  for (const q of questions) of(q.cr_id, q.cr_title).questions.push(q);
  for (const n of notices) of(n.cr_id, n.cr_title).notices.push(n);
  return [...groups.values()].sort((a, b) => latest(b) - latest(a));
}

/** The trigger's mark: the number of questions waiting, else a dot for an unseen notice. */
export function bellBadge(waiting: number, fresh: number): number | "dot" | null {
  if (waiting > 0) return waiting;
  return fresh > 0 ? "dot" : null;
}

/** "Updates in Comp plan FY27, 2 waiting, 1 new notice": the dot's meaning is in the name. */
export function bellName(project: string | null, waiting: number, fresh: number): string {
  const words = [
    waiting > 0 ? `${String(waiting)} waiting` : "",
    fresh > 0 ? `${String(fresh)} new notice${fresh === 1 ? "" : "s"}` : "",
  ].filter(Boolean);
  return [`Updates${project ? ` in ${project}` : ""}`, ...words].join(", ");
}

/** What the open feed shows under its heading: the picker's pointer, the skeleton until both lists
 * settle (so notices never pop in under the questions), the groups, or the empty state, which a
 * failed list replaces with its own error line. */
export function feedState(o: {
  needsChoice: boolean;
  loading: boolean;
  groups: number;
  failed: { inbox: string | null; notices: string | null };
}): "choose" | "loading" | "list" | "empty" | "failed" {
  if (o.needsChoice) return "choose";
  if (o.loading) return "loading";
  if (o.groups > 0) return "list";
  return o.failed.inbox || o.failed.notices ? "failed" : "empty";
}
