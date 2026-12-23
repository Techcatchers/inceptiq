"use client";

// Requests' list: 25 rows a page by offset, Show more
// appending the next 25 (a row a new request pushed onto the next page shows once), every page read
// again every 15 s while a shown row runs. The key holds the whole state after ["crs", pid], so
// invalidating ["crs", pid] still refreshes every list. While a new search or filter loads on the same
// tab, the old rows stay (the status says "Searching"); a new tab starts from its skeleton. With a
// search or a filter, a second small read of the tab as it is (no search, no filter) gives the counts
// before the search, for "4 of 18 match", and the facets' names, so a link whose filter hides every
// row still names it. The tab counts of the last tab hold while a new tab loads under the same
// search, so the bar doesn't flash its skeletons.
import { useState } from "react";
import { keepPreviousData, useInfiniteQuery, useQuery } from "@/lib/query";
import { fetchCrList } from "./api";
import { LIST_POLL_MS } from "./hooks";
import type { CrList, CrSummary } from "./list-schemas";
import { listQuery, type ListState } from "./list-state";

const PAGE = 25;

const running = (pages: CrList[] | undefined) =>
  pages?.some((p) => p.rows.some((r) => r.stage.state === "running")) ?? false;

/** The pages' rows, each once: offset paging repeats a row a new request pushed down a page. */
function rowsOf(pages: CrList[]): CrSummary[] {
  const seen = new Set<string>();
  return pages.flatMap((p) => p.rows.filter((r) => !seen.has(r.id) && Boolean(seen.add(r.id))));
}

/** The tab with no search and no filter, one row: read only when the search or a filter needs it. */
function useBase(pid: string | undefined, s: ListState) {
  return useQuery({
    queryKey: ["crs", pid, "base", s.list],
    queryFn: () => fetchCrList(pid ?? "", { scope: s.list, limit: "1" }),
    enabled: Boolean(pid) && (s.q.trim() !== "" || s.waiting !== null || s.by !== null),
  }).data;
}

/** The facets' names, kept as the facets change. */
function useLabels(facets: CrList["facets"] | undefined): Record<string, string> {
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [seen, setSeen] = useState<CrList["facets"] | null>(null);
  if (facets && facets !== seen) {
    setSeen(facets);
    const next = [
      ...facets.waiting.map((f) => [f.id, f.label] as const),
      ...facets.raised_by.map((p) => [p.id, p.name] as const),
    ];
    if (next.some(([id, name]) => labels[id] !== name))
      setLabels({ ...labels, ...Object.fromEntries(next) });
  }
  return labels;
}

/** `value`, or the last one seen while `key` is the same. */
function useHeld<T>(value: T | undefined, key: string): T | undefined {
  const [held, setHeld] = useState<{ key: string; value: T } | null>(null);
  if (value !== undefined && held?.value !== value) setHeld({ key, value });
  return value ?? (held?.key === key ? held.value : undefined);
}

export function useCrList(pid: string | undefined, s: ListState) {
  const query = listQuery(s);
  const q = s.q.trim();
  const list = useInfiniteQuery({
    queryKey: ["crs", pid, s.list, q, s.needsYou, s.waiting, s.by, s.sort],
    queryFn: ({ pageParam }) =>
      fetchCrList(pid ?? "", { ...query, limit: String(PAGE) }, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last: CrList, pages: CrList[]) => {
      const shown = pages.reduce((n, p) => n + p.rows.length, 0);
      return shown < last.total && last.rows.length > 0 ? shown : undefined;
    },
    enabled: Boolean(pid),
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[2] === s.list ? keepPreviousData(previous) : undefined,
    refetchInterval: (q) => (running(q.state.data?.pages) ? LIST_POLL_MS : false),
  });
  const pages = list.data?.pages ?? [];
  const first = pages.at(0);
  const base = useBase(pid, s);
  return {
    ...list,
    rows: rowsOf(pages),
    first,
    /** The list's rows under the search and filters, as the newest page counts them. */
    total: pages.at(-1)?.total ?? 0,
    /** Each tab's rows under the search; while a new tab loads, the last tab's. */
    counts: useHeld(first?.counts, q),
    /** This tab's rows before the search, for "4 of 18"; null while unknown. */
    before: (q ? base : first)?.counts[s.list] ?? null,
    /** A new search or filter is loading over the old rows. */
    searching: list.isPlaceholderData,
    /** Every filter option's name seen, by id: a chosen one that hides every row is out of the
     * list's facets, and "None waiting on finance" still names it. */
    labels: { ...useLabels(base?.facets), ...useLabels(first?.facets) },
    /** More than one page is shown: Show more's count stays when the last one arrives. */
    paged: pages.length > 1,
  };
}
