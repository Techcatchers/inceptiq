import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { run, SOFIA } from "@/test/cr1042";
import {
  draftError,
  entryParts,
  formatElapsed,
  saveError,
  secondsBetween,
  showsLock,
  showsRequest,
  stopError,
  stoppedBy,
  stoppedNext,
} from "./run";
import type { Cr, Entry } from "./schemas";

const cr = (over: Partial<Cr["run"]> = {}, questions = 0): Cr =>
  ({
    title: "This is a test flow",
    text: "This is a test flow. Read the models.",
    owner: SOFIA,
    counts: { questions, answered: 0, needs_you: 0 },
    run: run({ stage: "understand", state: "cancelled", ...over }),
  }) as Cr;

const STOPPED = {
  started_at: "2026-11-14T17:04:08Z",
  cancelled: { by: SOFIA, at: "2026-11-14T17:05:06Z" },
};

describe("the run timer's format", () => {
  it.each([
    [0, "0:00"],
    [42, "0:42"],
    [195, "3:15"],
    [3599, "59:59"],
    [3600, "1:00:00"],
    [3729, "1:02:09"],
    [-5, "0:00"],
  ])("%i s reads %s", (seconds, text) => {
    expect(formatElapsed(seconds)).toBe(text);
  });

  it("counts whole seconds, clamped at zero when the browser's clock runs behind", () => {
    expect(secondsBetween("2026-11-14T17:04:08Z", "2026-11-14T17:04:50.900Z")).toBe(42);
    expect(secondsBetween("2026-11-14T17:04:08Z", "2026-11-14T17:04:00Z")).toBe(0);
  });
});

describe("the request panel and the lock line", () => {
  it("leaves the panel out when the title already is the whole request", () => {
    expect(showsRequest({ title: "Pay 8% on closed deals", text: "Pay 8% on closed deals." })).toBe(
      false,
    );
    expect(showsRequest({ title: "Pay 8%", text: "Pay 8%. Net of credits." })).toBe(true);
  });

  it("shows the lock line to the owner and admins only, once approvals were requested", () => {
    const locked = cr({ edit_locked_at: "2026-11-13T10:41:00Z" });
    expect(showsLock(locked, SOFIA.id, false)).toBe(true);
    expect(showsLock(locked, "per_kenji.watanabe", true)).toBe(true);
    expect(showsLock(locked, "per_kenji.watanabe", false)).toBe(false);
    expect(showsLock(cr(), SOFIA.id, true)).toBe(false);
  });
});

describe("saving an edit", () => {
  it("refuses an empty request and one over 10,000 characters", () => {
    expect(draftError("   ")).toBe("Write the request before saving.");
    expect(draftError("x".repeat(10_001))).toMatch(/10,000 characters; it's 10,001/);
    expect(draftError("Pay 8%.")).toBeNull();
  });

  it("says why a save failed: who may edit, the server's reason, or that it wasn't reached", () => {
    expect(saveError(new ApiError(403, "Forbidden"), "Sofia Lindqvist")).toBe(
      "Only Sofia Lindqvist or an admin can edit this request.",
    );
    expect(saveError(new ApiError(409, "Read-only since approvals were requested"), "S")).toBe(
      "Not saved: Read-only since approvals were requested",
    );
    expect(saveError(new TypeError("Failed to fetch"), "S")).toBe(
      "Not saved: INCEPTIQ couldn't be reached. Your text is still here, so try again.",
    );
  });

  it("says LOGIQ had already finished when a stop finds nothing running", () => {
    expect(stopError(new ApiError(409, "Nothing is running"))).toBe("LOGIQ had already finished.");
    expect(stopError(new ApiError(503, "Down"))).toBe("LOGIQ didn't stop: Down");
  });
});

describe("the cancelled card's words", () => {
  it("says you, after how long, and that nothing was asked yet, to the owner", () => {
    const mine = cr({ ...STOPPED, can_edit: true, can_run_again: true });
    expect(stoppedBy(mine, SOFIA.id)).toEqual({
      by: "you",
      at: STOPPED.cancelled.at,
      tail: ", after 0:58, before LOGIQ asked anything",
    });
    expect(stoppedNext(mine, "Sofia")).toBe(
      "Nothing more is spent, and the work so far is kept. Edit request or Run again as written, at the top, starts it again.",
    );
  });

  it("names who stopped it, and who can restart it, to everyone else", () => {
    const theirs = cr(STOPPED, 2);
    expect(stoppedBy(theirs, "per_kenji.watanabe")?.by).toBe("Sofia Lindqvist");
    expect(stoppedBy(theirs, "per_kenji.watanabe")?.tail).toBe(", after 0:58");
    expect(stoppedNext(theirs, "Sofia")).toMatch(/^It runs again when Sofia edits the request/);
  });

  it("runs again as written once editing is locked", () => {
    const locked = cr({ ...STOPPED, stage: "explore", can_run_again: true });
    expect(stoppedNext(locked, "Sofia")).toBe(
      "The repos synced so far are kept, and nothing more is spent. The request is read-only now that approvals were requested: Run again as written, at the top, starts it again.",
    );
  });
});

describe("Conversation's ledger entries", () => {
  const entry = (type: string, text: string) =>
    ({
      type,
      text,
      actor: { kind: "person", id: "p", name: "Sofia Lindqvist", role: null },
    }) as Entry;

  it("says who cancelled, and keeps an edit's earlier text", () => {
    expect(entryParts(entry("run_cancelled", ""))).toEqual({
      lead: "Cancelled by Sofia Lindqvist",
      earlier: "",
    });
    expect(entryParts(entry("edited", "The old text."))).toEqual({
      lead: "Request edited by Sofia Lindqvist",
      earlier: "The old text.",
    });
    expect(entryParts(entry("message", "Hello"))).toEqual({ lead: "Hello", earlier: "" });
  });
});
