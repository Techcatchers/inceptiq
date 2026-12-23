"use client";

// A credentials connection's queries and actions (ADR 0013 §2, §6): save the credentials form (a
// database's, or a token's; ADR 0019), which tests it, and read the indexed tables for the picker. A save refreshes the project's connections.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@/lib/query";
import type { Connection } from "./api";
import { fetchTables, postCredentials, type CredentialParts } from "./database-api";
import { lastRead } from "./helpers";
import { key } from "./hooks";
import { reading } from "./reads";

/** Saves what `take()` gives when called: the form stays out of the mutation's variables, and the
 * mutation leaves the cache as soon as nothing watches it (`gcTime: 0`), so the password is never
 * kept there. */
export function useSaveCredentials(
  projectId: string,
  pluginId: string,
  take: () => CredentialParts | null,
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => {
      const parts = take();
      if (!parts) throw new Error("No form to save");
      return postCredentials(projectId, pluginId, parts);
    },
    gcTime: 0,
    onSuccess: () => client.invalidateQueries({ queryKey: key(projectId) }),
  });
}

/** The tables as last read; admins get each one's columns, marks and sample. Read again whenever
 * the connection's reads move on: a read started or finished. */
export const useTables = (projectId: string, connection: Connection) =>
  useQuery({
    queryKey: ["tables", projectId, connection.id, lastRead(connection), reading([connection])],
    queryFn: () => fetchTables(projectId, connection.id),
    placeholderData: keepPreviousData,
  });
