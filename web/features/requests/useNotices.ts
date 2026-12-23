"use client";

// Follow-up notices (ADR 0015 §13): the bell's list,
// seen, and Dismiss with Undo through one store, so For you's card and the bell's row hold, undo and
// leave together. The store is a query-cache entry (per client, so per sign-in): `held` maps a notice
// to where Dismiss was pressed (only there does Undo take focus), `gone` hides it until the next reads
// drop it, `errors` says what failed in place. Every call for one notice waits for the one before, so
// a dismiss and its Undo never cross.
import { useEffect } from "react";
import { messageOf } from "@/lib/api/client";
import { useQuery, useQueryClient } from "@/lib/query";
import { dismissNotice, fetchNotices, markNoticesSeen } from "./notice-api";
import type { NoticeItem } from "./notice-schemas";

const NOTICES = ["notices"] as const;
const HOLDS = ["notice-holds"] as const;

/** One project's undismissed notices, newest first (the bell); `null` is idle, waiting for one. */
export const useNotices = (pid: string | null) =>
  useQuery({
    queryKey: [...NOTICES, pid],
    queryFn: () => fetchNotices(pid ?? ""),
    enabled: pid !== null,
  });

/** Mark these notices seen, once per new set: the bell's dot clears at once. A failed POST is silent;
 * the next read brings `seen: false` back, and the next open sends it again. */
export function useMarkSeen(ids: readonly number[]) {
  const client = useQueryClient();
  const key = ids.join(",");
  useEffect(() => {
    if (!key) return;
    const seen = new Set(key.split(",").map(Number));
    client.setQueriesData<NoticeItem[]>({ queryKey: NOTICES }, (old) =>
      old?.map((i) => (seen.has(i.notice.id) ? { ...i, notice: { ...i.notice, seen: true } } : i)),
    );
    markNoticesSeen([...seen]).catch(() => undefined);
  }, [client, key]);
}

export type From = "card" | "bell";
type Holds = {
  held: Readonly<Record<number, From>>;
  gone: readonly number[];
  errors: Readonly<Record<number, string>>;
};
const EMPTY: Holds = { held: {}, gone: [], errors: {} };

const omit = <V>(record: Readonly<Record<number, V>>, id: number): Record<number, V> =>
  Object.fromEntries(Object.entries(record).filter(([k]) => Number(k) !== id));

const chain = new Map<number, Promise<unknown>>();
/** Run `call` for this notice once the one before it has settled. */
function inTurn(id: number, call: () => Promise<void>): Promise<void> {
  const run = (chain.get(id) ?? Promise.resolve()).then(call);
  chain.set(
    id,
    run.catch(() => undefined),
  );
  return run;
}

export function useNoticeHolds() {
  const client = useQueryClient();
  const { data: holds } = useQuery({
    queryKey: HOLDS,
    queryFn: () => EMPTY,
    initialData: EMPTY,
    staleTime: Infinity,
  });
  const now = () => client.getQueryData<Holds>(HOLDS) ?? EMPTY;
  const patch = (next: (h: Holds) => Holds) => {
    client.setQueryData<Holds>(HOLDS, (h) => next(h ?? EMPTY));
  };
  const hold = (id: number, from: From, error?: string) => {
    patch((h) => ({
      ...h,
      held: { ...h.held, [id]: from },
      errors: error ? { ...h.errors, [id]: error } : omit(h.errors, id),
    }));
  };
  return {
    holds,
    /** Hold it with Undo, and dismiss it; a failed dismiss brings it back with the error. */
    dismiss: (id: number, from: From) => {
      hold(id, from);
      inTurn(id, () => dismissNotice(id, false)).catch((e: unknown) => {
        patch((h) => ({
          ...h,
          held: omit(h.held, id),
          errors: { ...h.errors, [id]: `Couldn't dismiss it: ${messageOf(e)} Try again.` },
        }));
      });
    },
    /** Put it back; a failed Undo leaves it dismissed, held again with the error. */
    undo: (id: number) => {
      const from = now().held[id] ?? "card";
      patch((h) => ({ ...h, held: omit(h.held, id), errors: omit(h.errors, id) }));
      inTurn(id, () => dismissNotice(id, true)).catch((e: unknown) => {
        hold(id, from, `Couldn't undo: ${messageOf(e)} It stays dismissed.`);
      });
    },
    /** The Undo window ended: it leaves both places, and both are read again. */
    close: (id: number) => {
      if (!(id in now().held)) return;
      patch((h) => ({ held: omit(h.held, id), gone: [...h.gone, id], errors: omit(h.errors, id) }));
      void client.invalidateQueries({ queryKey: NOTICES });
      void client.invalidateQueries({
        queryKey: ["cr-tab"],
        predicate: (q) => q.queryKey[2] === "for-you",
      });
    },
  };
}
