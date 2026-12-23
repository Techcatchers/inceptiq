// Attach a ticket, the pure parts:
// why Attach is disabled, the picker's rows grouped by ticket project, and the honest line when
// more tickets wait than the server sent. No system is named here: a name only ever comes from the
// project's own connected systems (AGENTS.md rule 9).
import { listed } from "@/features/integrations/helpers";
import type { Schemas } from "@/lib/api/client";
import { formatCount } from "@/lib/numbers";
import type { PickerGroup, PickerItem } from "@/ui/picker";
import type { Ticket, Tickets } from "./ticket-schemas";

/** The ticket a request is attached to, as a send carries it (`CrIn.ticket`) and the mark names it.
 * The CR links by (project, system, key), so a later sync finds it instead of opening a second one. */
export type Attached = Schemas["TicketIn"];

/** What the composer does about an attached ticket: the one attached, whose mark shows above the
 * box, and what happens when one is chosen or its mark is removed. */
export interface Attach {
  ticket: Attached | null;
  onChoose: (ticket: Ticket) => void;
  onRemove: () => void;
}

/** No ticket attached, and nowhere to put one (a reply box, a test): Attach shows text only. */
export const NO_ATTACH: Attach = {
  ticket: null,
  onChoose: () => undefined,
  onRemove: () => undefined,
};

/** Attach while the composer takes text alone: before the list is known, with no ticket system
 * connected, and whenever the list can't be read (a viewer's 403 among them). */
export const TEXT_ONLY = "Text only for now";

/** A row's ID: unique across systems, since two of them can both hold a "REQ-1". */
export const ticketId = (ticket: Pick<Ticket, "system" | "key">) =>
  `${ticket.system}:${ticket.key}`;

/** Why Attach is disabled, or null when it opens the list. `names` are the connected ticket systems'
 * own names, as the integration gives them; with none to name, the reason says it plainly. */
export function attachReason(tickets: Tickets | null, names: string[]): string | null {
  if (!tickets || tickets.state === "not_connected") return TEXT_ONLY;
  if (tickets.state === "ready") return null;
  return names.length > 0 ? `Nothing is waiting in ${listed(names)}` : "Nothing is waiting";
}

/** The waiting tickets as picker rows, grouped by the ticket project they came from. The server's
 * order (the newest change first) is kept inside each group, and a group appears where its first
 * ticket does. */
export function ticketGroups(tickets: Ticket[]): PickerGroup<"ticket">[] {
  const groups = new Map<string, PickerGroup<"ticket">>();
  for (const ticket of tickets) {
    const group = groups.get(ticket.resource) ?? { label: ticket.resource_name, items: [] };
    const row: PickerItem<"ticket"> = {
      id: ticketId(ticket),
      code: ticket.key,
      name: ticket.summary,
      kind: "ticket",
      ...(ticket.reporter ? { meta: ticket.reporter } : {}),
    };
    group.items.push(row);
    groups.set(ticket.resource, group);
  }
  return [...groups.values()];
}

/** The line under the picker's title when more wait than the server sent, so the list never implies
 * it is everything; null when it holds them all. */
export function waitingNote({ tickets, waiting }: Tickets): string | null {
  if (waiting <= tickets.length) return null;
  return `The ${formatCount(tickets.length)} most recently changed, of ${formatCount(waiting)} waiting.`;
}

/** The ticket a picked row stands for; null when the list moved on under it. */
export const ticketOf = (tickets: Ticket[], id: string): Ticket | null =>
  tickets.find((ticket) => ticketId(ticket) === id) ?? null;
