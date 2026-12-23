"use client";

// The composer's Attach, as the API leaves it:
// the project's waiting tickets, the reason Attach is disabled while there's one,
// and the rows to pick from. The list is read once a project is on screen, and again when it goes
// stale, so the picker opens on what the last ticket sync left. Only an editor or admin may read it,
// so a viewer never asks; a failed read (a 403 among them) leaves Attach as it is with no system
// connected, never an error over the composer.
import { useManifests } from "@/features/integrations/hooks";
import { useCanEdit } from "@/lib/auth/can";
import { logClientError } from "@/lib/log";
import { useQuery } from "@/lib/query";
import { fetchTickets } from "./api";
import type { Ticket } from "./ticket-schemas";
import { attachReason, ticketGroups, ticketOf, waitingNote } from "./tickets";

/** A ticket system is read every 30 s in the background (ADR 0011 §3), so the list is good that long. */
const STALE_MS = 30_000;

export const ticketsKey = (projectId: string) => ["tickets", projectId] as const;

export interface TicketList {
  /** Why Attach is disabled; null when it opens the list. */
  reason: string | null;
  groups: ReturnType<typeof ticketGroups>;
  /** The line under the picker's title when more wait than the server sent. */
  note: string | null;
  /** The ticket a picked row stands for. */
  ticketOf: (id: string) => Ticket | null;
}

export function useTickets(projectId: string): TicketList {
  const mayAttach = useCanEdit("ChangeRequest");
  const tickets = useQuery({
    queryKey: ticketsKey(projectId),
    queryFn: async () => {
      try {
        return await fetchTickets(projectId);
      } catch (error) {
        // Attach falls back to text only, so the failure is never on screen: record it instead.
        logClientError(error, "requests.tickets");
        throw error;
      }
    },
    enabled: Boolean(projectId) && mayAttach,
    staleTime: STALE_MS,
  });
  const manifests = useManifests();
  const data = tickets.data ?? null;
  // The system's own name, as the integration gives it: never a word of ours (AGENTS.md rule 9).
  const names = (data?.sources ?? []).map(
    (source) => manifests.data?.find((m) => m.id === source.system)?.name ?? source.system,
  );
  return {
    reason: attachReason(data, names),
    groups: data ? ticketGroups(data.tickets) : [],
    note: data ? waitingNote(data) : null,
    ticketOf: (id) => ticketOf(data?.tickets ?? [], id),
  };
}
