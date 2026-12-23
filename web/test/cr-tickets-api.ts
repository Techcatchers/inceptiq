// The waiting tickets a request can be attached to (GET …/tickets), for test/cr-api.ts: the three
// states the API computes, and a viewer's 403. The default world has no ticket system connected, as
// the fixtures' project has only a code connection, so Attach reads "Text only for now" as it did
// before the picker existed.
import { DISP, REQ, type S } from "./fixtures";

const SITE = "https://kestrel.atlassian.net/browse";

/** What GET …/tickets answers in a test's world; `undefined` is `not_connected` with no source,
 * which is the fixtures' project: it has a code connection and no ticket system. */
export type TicketsState = Partial<S["TicketsOut"]> | "forbidden";

/** One synced ticket, keyed in its own system. */
export function ticket(over: Partial<S["TicketOut"]> & { key: string }): S["TicketOut"] {
  const summary = over.summary ?? `${over.key}'s summary`;
  return {
    system: "jira",
    connection_id: "con_jira",
    resource: REQ,
    resource_name: "REQ · Change requests",
    summary,
    request: `${summary}\n\nThe description, as the ticket holds it.`,
    url: `${SITE}/${over.key}`,
    reporter: "Priya Raman",
    updated: "2026-11-26T09:12:00Z",
    synced_at: "2026-11-26T09:40:00Z",
    ...over,
  };
}

const SOURCE: S["TicketSourceOut"] = {
  connection_id: "con_jira",
  system: "jira",
  enabled: true,
  health: "ok",
};

/** The two waiting tickets the specs pick from, in two ticket projects. */
export const WAITING: S["TicketOut"][] = [
  ticket({ key: "REQ-14", summary: "Commission on renewals is paid twice" }),
  ticket({
    key: "DISP-3",
    resource: DISP,
    resource_name: "DISP · Disputes",
    summary: "Credit note after payout isn't flagged",
    reporter: null,
  }),
];

/** `ready` with the two waiting tickets, unless the world says otherwise. */
export const tickets = (over: Partial<S["TicketsOut"]> = {}): Partial<S["TicketsOut"]> => ({
  state: "ready",
  sources: [SOURCE],
  tickets: WAITING,
  waiting: WAITING.length,
  limit: 100,
  ...over,
});

/** A ticket system connected with nothing waiting. */
export const noneWaiting = (): Partial<S["TicketsOut"]> => ({
  state: "none_waiting",
  sources: [SOURCE],
  tickets: [],
  waiting: 0,
});

const NOT_CONNECTED: S["TicketsOut"] = {
  state: "not_connected",
  sources: [],
  tickets: [],
  waiting: 0,
  limit: 100,
};

/** The reply for GET …/tickets, for MSW and for page.route. */
export function ticketsReply(state?: TicketsState): { status: number; body: unknown } {
  if (state === "forbidden")
    return { status: 403, body: { detail: "Only an editor or an admin can send a request." } };
  return { status: 200, body: { ...NOT_CONNECTED, ...(state ?? {}) } };
}
