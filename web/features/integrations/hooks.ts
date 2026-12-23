"use client";

// Queries and actions for a project's connections (ADR 0003 §2). Admins re-check each connection on the
// vendor when an Integrations page opens; everyone else, and the project banner on every page, read the
// stored state. The re-check isn't repeated on window focus: each one is a POST that pages the user's
// installations on the vendor and writes the row, against GitHub's 5,000-requests-an-hour limit.
// While a repo or model is read in the background, the stored rows are re-read every few seconds,
// never re-checked, until every read has settled.
import { logClientError } from "@/lib/log";
import { leaveFor } from "@/lib/navigate";
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import {
  deleteConnection,
  fetchConnections,
  fetchManifests,
  putConnection,
  refreshConnection,
  requestReconnect,
  startConnect,
  syncConnection,
  type Connection,
  type Scope,
} from "./api";
import { isReconnectNeeded, needsReconnect } from "./helpers";
import { markQueued, reading } from "./reads";
import { rememberReturn } from "./storage";
import { isTickets } from "./tickets-helpers";

export const key = (projectId: string | undefined) => ["connections", projectId] as const;
const POLL_MS = 3_000;
/** A tickets connection is read every 30 s in the background (ADR 0011 §3): its pages follow. */
const TICKETS_POLL_MS = 30_000;

export const useManifests = () => useQuery({ queryKey: ["integrations"], queryFn: fetchManifests });

export interface Connections {
  rows: Connection[];
  /** IDs whose re-check failed just now: they show the last stored check, and say so. */
  stale: string[];
}

async function loadConnections(projectId: string, refresh: boolean): Promise<Connections> {
  const rows = await fetchConnections(projectId);
  if (!refresh) return { rows, stale: [] };
  const results = await Promise.allSettled(rows.map((row) => refreshConnection(projectId, row.id)));
  const stale: string[] = [];
  const fresh = rows.map((row, i): Connection => {
    const result = results[i];
    if (result?.status === "fulfilled") return result.value;
    // A dead sign-in is stored as needs_reconnect by the API; this row was read just before.
    if (isReconnectNeeded(result?.reason)) return { ...row, health: "needs_reconnect" };
    logClientError(result?.reason, "integrations.refresh");
    stale.push(row.id);
    return row;
  });
  return { rows: fresh, stale };
}

/** A connection read every 30 s in the background that a page may follow: on and still signed in. */
const followed = (c: Connection) => isTickets(c.plugin_id) && c.enabled && !needsReconnect(c);

/** `refresh` for admins only: the re-check is admin-only, so others see the stored health. `follow`:
 * the page shows a tickets connection's reads, so it re-reads the rows every 30 s (only the connection
 * page and the Connected step do; never the banner or the overview). */
export function useConnections(
  projectId: string | undefined,
  refresh = false,
  { follow = false }: { follow?: boolean } = {},
) {
  const client = useQueryClient();
  const queryKey = [...key(projectId), refresh] as const;
  const query = useQuery({
    queryKey,
    queryFn: () => loadConnections(projectId ?? "", refresh),
    enabled: Boolean(projectId),
    staleTime: refresh ? 0 : 5_000,
    refetchOnWindowFocus: !refresh,
  });
  // The poll: a GET of the stored rows into the query above, which keeps its `stale` list. Its own key
  // sits outside `key()`, so writes that update the connections' cache leave it alone.
  const busy = reading(query.data?.rows);
  const tickets = follow && (query.data?.rows.some(followed) ?? false);
  const every = busy ? POLL_MS : TICKETS_POLL_MS;
  useQuery({
    queryKey: ["connections-poll", projectId, refresh],
    queryFn: async () => {
      const rows = await fetchConnections(projectId ?? "");
      client.setQueryData<Connections>(queryKey, (old) => old && { ...old, rows });
      return rows;
    },
    enabled: Boolean(projectId) && (busy || tickets),
    refetchInterval: every,
    // The rows were read just now: the first poll waits a full interval.
    initialData: [],
    staleTime: every,
  });
  return query;
}

/** "Try again": queue these repos or models again. They show as reading at once, and the poll
 * follows them; the vendor isn't re-checked. */
export function useSyncNow(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (refs: string[]) => syncConnection(projectId, connectionId, refs),
    onSuccess: ({ queued, already }) => {
      client.setQueriesData<Connections>(
        { queryKey: key(projectId) },
        (old) => old && markQueued(old, connectionId, [...queued, ...already]),
      );
    },
  });
}

type StartConnect = { plugin: string; returnTo?: string };

/** Leaves for the vendor's sign-in. A reconnect remembers where it started, to come back there. */
export function useStartConnect(projectId: string) {
  return useMutation({
    mutationFn: ({ plugin }: StartConnect) => startConnect(projectId, plugin),
    onSuccess: ({ redirect_url }, { returnTo }) => {
      if (returnTo) rememberReturn(returnTo);
      leaveFor(redirect_url);
    },
  });
}

/** "Use 2 repos": saves the scope, switches it on, then runs the health check behind it. */
export function useSaveScope(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (scope: Scope) => {
      await putConnection(projectId, connectionId, { scope, enabled: true });
      return refreshConnection(projectId, connectionId);
    },
    onSettled: () => client.invalidateQueries({ queryKey: key(projectId) }),
  });
}

export function useDisconnect(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => deleteConnection(projectId, connectionId),
    onSuccess: () => client.invalidateQueries({ queryKey: key(projectId) }),
  });
}

/** "Ask an admin to reconnect": the API records who asked and when. Nobody is notified; admins read
 * it in the reconnect banners. */
export function useRequestReconnect(projectId: string, connectionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => requestReconnect(projectId, connectionId),
    onSuccess: () => client.invalidateQueries({ queryKey: key(projectId) }),
  });
}
