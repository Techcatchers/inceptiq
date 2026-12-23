// The tickets a request can be attached to (GET …/tickets).
// `state` is the server's word for what Attach should be, so the web
// never reads a reason out of an empty list, and `sources` names the project's connected ticket
// systems in all three states. Validated at the boundary, and tied to the generated type.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

/** One synced ticket no change request was made from. */
const TicketSchema = declared<Schemas["TicketOut"]>()(
  z.object({
    /** The connection's plugin ID, which a send carries back as `ticket.system`. */
    system: z.string(),
    connection_id: z.string(),
    /** "REQ-1", in its own system. */
    key: z.string(),
    resource: z.string(),
    /** The ticket project's name: the picker groups by it. */
    resource_name: z.string(),
    summary: z.string(),
    /** The summary, a blank line, then the description: what fills the composer, byte for byte what
     * a CR synced from this ticket holds. */
    request: z.string(),
    url: z.string(),
    reporter: z.string().nullable(),
    updated: z.string(),
    synced_at: z.string(),
  }),
);
export type Ticket = z.infer<typeof TicketSchema>;

const SourceSchema = declared<Schemas["TicketSourceOut"]>()(
  z.object({
    connection_id: z.string(),
    system: z.string(),
    enabled: z.boolean(),
    health: z.string().nullable(),
  }),
);

export const TicketsSchema = declared<Schemas["TicketsOut"]>()(
  z.object({
    state: z.enum(["ready", "none_waiting", "not_connected"]),
    /** The project's connected ticket systems, sent in all three states. */
    sources: z.array(SourceSchema),
    /** At most `limit` of them, the newest change first. */
    tickets: z.array(TicketSchema),
    /** How many wait in all, which may be more than `tickets` holds. */
    waiting: z.number(),
    limit: z.number(),
  }),
);
export type Tickets = z.infer<typeof TicketsSchema>;
