// Attach a ticket, the pure parts: the reason Attach is disabled in each state the API sends, the
// picker's rows grouped by ticket project, and the line that keeps the list honest when more wait
// than the server sent.
import { describe, expect, it } from "vitest";
import { noneWaiting, ticket, tickets, WAITING } from "@/test/cr-tickets-api";
import type { Tickets } from "./ticket-schemas";
import { attachReason, TEXT_ONLY, ticketGroups, ticketOf, waitingNote } from "./tickets";

const world = (over: Partial<Tickets> = {}): Tickets =>
  ({ ...tickets(), limit: 100, ...over }) as Tickets;

describe("why Attach is disabled", () => {
  it("says text only before the list is known", () => {
    expect(attachReason(null, [])).toBe(TEXT_ONLY);
  });

  it("says text only with no ticket system connected", () => {
    expect(attachReason(world({ state: "not_connected", sources: [], tickets: [] }), [])).toBe(
      TEXT_ONLY,
    );
  });

  it("names the connected system when nothing is waiting", () => {
    const none = world(noneWaiting());
    expect(attachReason(none, ["Jira"])).toBe("Nothing is waiting in Jira");
    expect(attachReason(none, ["Jira", "Linear"])).toBe("Nothing is waiting in Jira and Linear");
  });

  it("says it plainly when the system has no name to give", () => {
    expect(attachReason(world(noneWaiting()), [])).toBe("Nothing is waiting");
  });

  it("opens once the API says ready", () => {
    expect(attachReason(world(), ["Jira"])).toBeNull();
  });
});

describe("the picker's rows", () => {
  it("groups by ticket project, keeping the server's order, with the key, summary and reporter", () => {
    const groups = ticketGroups(WAITING);
    expect(groups.map((g) => g.label)).toEqual(["REQ · Change requests", "DISP · Disputes"]);
    expect(groups[0]?.items[0]).toEqual({
      id: "jira:REQ-14",
      code: "REQ-14",
      name: "Commission on renewals is paid twice",
      kind: "ticket",
      meta: "Priya Raman",
    });
    // No reporter on the ticket: no meta line invented for it.
    expect(groups[1]?.items[0]).not.toHaveProperty("meta");
  });

  it("keeps two systems' same key apart", () => {
    const both = [ticket({ key: "REQ-1" }), ticket({ key: "REQ-1", system: "other" })];
    expect(ticketGroups(both).flatMap((g) => g.items.map((i) => i.id))).toEqual([
      "jira:REQ-1",
      "other:REQ-1",
    ]);
  });

  it("gives back the ticket a row stands for, and nothing for a row that has gone", () => {
    expect(ticketOf(WAITING, "jira:DISP-3")?.key).toBe("DISP-3");
    expect(ticketOf(WAITING, "jira:REQ-99")).toBeNull();
  });
});

describe("the waiting line", () => {
  it("says nothing while the list holds them all", () => {
    expect(waitingNote(world({ waiting: 2 }))).toBeNull();
  });

  it("says how many of how many once the cap bites", () => {
    const capped = world({
      tickets: [...Array<null>(100)].map((_, i) => ticket({ key: `R-${String(i)}` })),
    });
    expect(waitingNote({ ...capped, waiting: 1432 })).toBe(
      "The 100 most recently changed, of 1,432 waiting.",
    );
  });
});
