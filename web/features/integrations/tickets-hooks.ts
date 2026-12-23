"use client";

// Queries and actions for a tickets connection (ADR 0011 §6): check the intake filter without saving
// it, save or remove it, the issues waiting for an owner, and "This is…", which links a reporter's
// account to a person so the next 30-s check releases the issue. Admin-only on the backend.
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import { patchIdentities, type Person } from "@/features/profile/api";
import { PEOPLE_KEY } from "@/features/profile/hooks";
import { fetchConnections, fetchHeld, putConnection, type Connection } from "./api";
import { key, type Connections } from "./hooks";

/** The scope with this filter: empty means no rule, so the projects are read for context only. */
const withFilter = (resources: string[], filter: string) => ({
  all: false,
  resources,
  intake: filter.trim() ? { filter: filter.trim() } : null,
});

/** "Check filter": the vendor counts the matches without anything being saved (`dry_run`); a 422
 * carries its words. The projects are the ones on screen, picked or not yet saved. */
export function useCheckFilter(projectId: string, c: Connection) {
  return useMutation({
    mutationFn: ({ filter, resources }: { filter: string; resources: string[] }) =>
      putConnection(projectId, c.id, {
        scope: withFilter(resources, filter),
        enabled: c.enabled,
        dry_run: true,
      }),
  });
}

/** "Save filter" on the connection page: the same projects, the new rule (none when empty). */
export function useSaveIntake(projectId: string, c: Connection) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (filter: string) =>
      putConnection(projectId, c.id, {
        scope: withFilter(c.scope.resources, filter),
        enabled: c.enabled,
      }),
    onSuccess: (saved) => {
      client.setQueriesData<Connections>(
        { queryKey: key(projectId) },
        (old) => old && { ...old, rows: old.rows.map((r) => (r.id === saved.id ? saved : r)) },
      );
    },
  });
}

const RELEASE_POLL_MS = 10_000;

/** The issues waiting for an owner. `releasing`: an issue was just linked, so re-read every 10 s to
 * see it leave the list (the caller stops after 60 s), with the connection, whose `released`
 * (written on the same tick a key leaves the list) names the CR. */
export function useHeld(projectId: string, c: Connection, releasing: boolean) {
  const client = useQueryClient();
  return useQuery({
    queryKey: ["held", projectId, c.id],
    queryFn: async () => {
      const [issues, rows] = await Promise.all([
        fetchHeld(projectId, c.id),
        fetchConnections(projectId),
      ]);
      client.setQueriesData<Connections>(
        { queryKey: key(projectId) },
        (old) => old && { ...old, rows },
      );
      const fresh = rows.find((r) => r.id === c.id);
      const released = Object.values(fresh?.sync.resources ?? {}).flatMap((r) => r.released ?? []);
      return { issues, released };
    },
    refetchInterval: releasing ? RELEASE_POLL_MS : false,
  });
}

/** "This is…": sets the person's account on this system; the API keeps their others. */
export function useLinkReporter(pluginId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ person, account }: { person: Person; account: string }) =>
      patchIdentities(person.id, { [pluginId]: account }),
    onSuccess: () => client.invalidateQueries({ queryKey: PEOPLE_KEY }),
  });
}
