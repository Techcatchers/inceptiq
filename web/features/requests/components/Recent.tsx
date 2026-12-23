"use client";

// Home's Recent (ADR 0004 §7, list_crs; the request-rows design): the
// project's requests in the list the suggestions share (ui/row-list), its header counting them. Each row
// is one link, to the request's For you; it covers the row. `grouped` (My requests, Involved, Home)
// splits them into Needs you, then In progress, newest first inside each (the API's order); an empty
// group isn't drawn, and each heading counts its whole group. Home passes `initial`: the first few in
// that order, then Show more (ui/row-list-more, shared with the suggestions); a group's band shows
// with its first shown row. Requests' lists are flat, with columns (RequestList).
import { RowGroup } from "@/ui/row-group";
import { RowList } from "@/ui/row-list";
import { ShowMoreRows, useShowMore } from "@/ui/row-list-more";
import type { CrSummary } from "../list-schemas";
import { RequestRow } from "./RequestRow";

const RECENT_H = "recent-h";

/** The user, 19 Nov 2026: Needs you whenever the next step is the caller's (a primary that isn't
 * Stop), so a failed run with Try again, or a stopped one with Edit request, counts: the API's
 * `needs_you`, as Requests' tag reads it. A stable split, so the API's order holds in each group. */
function groupsOf(crs: CrSummary[]): { title: string; rows: CrSummary[] }[] {
  return [
    { title: "Needs you", rows: crs.filter((cr) => cr.needs_you) },
    { title: "In progress", rows: crs.filter((cr) => !cr.needs_you) },
  ];
}

/** The groups with any of the first `shown` rows (in grouped order), each with the rows it shows. */
function shownOf(groups: { title: string; rows: CrSummary[] }[], shown: number) {
  return groups
    .map((g, i) => {
      const before = groups.slice(0, i).reduce((sum, h) => sum + h.rows.length, 0);
      return { ...g, take: g.rows.slice(0, Math.max(0, shown - before)) };
    })
    .filter((g) => g.take.length > 0);
}

export function Recent({
  crs,
  grouped = false,
  initial,
}: {
  crs: CrSummary[];
  /** Needs you, then In progress. */
  grouped?: boolean;
  /** Show only the first this many, then Show more. Absent: the whole list. */
  initial?: number;
}) {
  const groups = grouped ? groupsOf(crs) : null;
  const ordered = groups ? groups.flatMap((g) => g.rows) : crs;
  const paging = useShowMore(ordered.length, {
    initial,
    focus: (i) => {
      document.querySelector<HTMLElement>(`[data-cr="${ordered[i]?.id ?? ""}"] a`)?.focus();
    },
  });
  const shown = ordered.slice(0, paging.shown);
  const row = (cr: CrSummary) => <RequestRow key={cr.id} cr={cr} />;
  const bands = groups
    ? shownOf(groups, shown.length).map((g, i) => (
        <RowGroup key={g.title} title={g.title} count={g.rows.length} first={i === 0}>
          {g.take.map(row)}
        </RowGroup>
      ))
    : undefined;
  const n = crs.length;
  return (
    <div className="@container">
      <RowList
        title="Recent"
        headingId={RECENT_H}
        meta={`${String(n)} ${n === 1 ? "request" : "requests"}`}
        groups={bands}
        status={paging.status}
        footer={paging.more && <ShowMoreRows onPress={paging.more} />}
      >
        {bands ? undefined : shown.map(row)}
      </RowList>
    </div>
  );
}
