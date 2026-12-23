import { describe, expect, it } from "vitest";
import { act, stageAt } from "@/test/stage";
import {
  anchorOf,
  announceOf,
  buildingStage,
  hrefOf,
  labelOf,
  lookOf,
  metaOf,
  needsYou,
  rowWords,
  stepWords,
} from "./stage";

const approve = act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true });
const APPROVE = stageAt({
  step: "approve",
  state: "action",
  label: "PROTOLAB's results are ready for you to approve",
  action: approve,
});
const review = act("Review the simulation", { tab: "simulate" });
const WAIT = stageAt({ step: "approve", state: "waiting", label: "Waiting on Sofia" });

describe("the stage's button rule: one primary per view", () => {
  it("is the primary off the tab that commits it, and secondary with the same label on it", () => {
    expect(lookOf(approve, APPROVE, "foryou")).toBe("primary");
    expect(lookOf(approve, APPROVE, "impact")).toBe("primary");
    expect(lookOf(approve, APPROVE, "simulate")).toBe("secondary");
  });

  it("makes a quiet look a ghost, left out on the tab it opens", () => {
    expect(lookOf(review, WAIT, "foryou")).toBe("ghost");
    expect(lookOf(review, WAIT, "simulate")).toBeNull();
  });

  it("shows a quiet look as secondary once the stage is done; the Contract page is never a tab here", () => {
    const open = act("Open contract v2", { tab: "contract", contract_version: 2 });
    const done = stageAt({ step: "contract", state: "done", label: "Contract v2 signed" });
    expect(lookOf(open, done, "contract")).toBe("secondary");
    const sign = act("Sign contract v2", { tab: "contract", at: "sign", primary: true });
    expect(lookOf(sign, done, "contract")).toBe("primary");
  });

  it("makes a simulation that didn't hold's Run again secondary on Simulate, beside the card's own", () => {
    const again = act("Run again", { kind: "rerun_simulation", tab: "simulate", primary: true });
    const unheld = stageAt({
      step: "simulate",
      state: "action",
      label: "The simulation didn't hold",
      mark: "unheld",
    });
    expect(lookOf(again, unheld, "simulate")).toBe("secondary");
    expect(lookOf(again, unheld, "foryou")).toBe("primary");
    expect(stepWords({ key: "simulate", state: "current" }, unheld)).toBe("now, didn't hold");
  });

  it("keeps Try again primary and Edit request secondary wherever they show", () => {
    const retry = act("Try again", { kind: "retry", primary: true });
    expect(lookOf(retry, WAIT, "simulate")).toBe("primary");
    expect(lookOf(act("Edit request", { kind: "edit" }), WAIT, "foryou")).toBe("secondary");
  });
});

describe("the button's words on the tab on screen", () => {
  const answer = act("Answer 2 questions", { tab: "foryou", at: "question:Q-1", primary: true });
  const stated = act("Approve 1 stated rule", { tab: "foryou", at: "question:Q-2", primary: true });
  const sign = act("Sign contract v2", {
    tab: "contract",
    at: "sign",
    contract_version: 2,
    primary: true,
  });

  it("names where a commit-only button goes off the tab that commits it, never the action", () => {
    for (const tab of ["foryou", "conversation", "timeline", "contract"] as const)
      expect(labelOf(approve, tab)).toBe("Review in Simulate");
    expect(labelOf(answer, "impact")).toBe("Review in For you");
    expect(labelOf(stated, "timeline")).toBe("Review in For you");
    // The Contract page is never a CR tab: Sign is always a trip there.
    expect(labelOf(sign, "foryou")).toBe("Review contract v2");
    expect(labelOf(sign, "contract")).toBe("Review contract v2");
  });

  it("says it jumps on the tab that holds the commit, beside that tab's own control", () => {
    expect(labelOf(approve, "simulate")).toBe("Go to approval");
    expect(labelOf(answer, "foryou")).toBe("Go to the question");
  });

  it("keeps the API's words for a button that acts here, or already only opens something", () => {
    expect(labelOf(act("Try again", { kind: "retry", primary: true }), "timeline")).toBe(
      "Try again",
    );
    const read = act("See what PROTOLAB read", { tab: "simulate", at: "nologic", primary: true });
    expect(labelOf(read, "foryou")).toBe("See what PROTOLAB read");
    expect(labelOf(act("View simulation", { tab: "simulate" }), "foryou")).toBe("View simulation");
    expect(
      labelOf(act("Open contract v2", { tab: "contract", contract_version: 2 }), "foryou"),
    ).toBe("Open contract v2");
  });
});

describe("where a button goes", () => {
  it("opens a tab at its anchor, the Contract page at its version, or another request", () => {
    expect(hrefOf("CR-1042", approve)).toBe("/requests/?cr=CR-1042&tab=simulate&at=approve");
    const sign = act("Sign contract v2", { tab: "contract", at: "sign", contract_version: 2 });
    expect(hrefOf("CR-1042", sign)).toBe("/requests/contract/?cr=CR-1042&tab=overview&v=2&at=sign");
    expect(hrefOf("CR-1042", act("Open CR-1061", { at: "cr:CR-1061" }))).toBe(
      "/requests/?cr=CR-1061&tab=foryou",
    );
    expect(hrefOf("CR-1042", act("See it", { tab: "foryou" }))).toBe(
      "/requests/?cr=CR-1042&tab=foryou",
    );
  });

  it("maps each anchor to the heading that takes focus", () => {
    expect(anchorOf("approve")).toBe("approve-behaviour");
    expect(anchorOf("nologic")).toBe("no-logic");
    expect(anchorOf("question:Q-1042-05")).toBe("question-Q-1042-05");
    expect(anchorOf("sign")).toBeNull();
  });
});

describe("the stage's words", () => {
  it("puts the lead and the time after the detail, or the time first with no lead", () => {
    const since = "2026-11-13T09:00:00Z";
    expect(
      metaOf({ ...APPROVE, detail: "1 more is with Finance", since_lead: "asked", since }),
    ).toEqual({ before: "1 more is with Finance · asked ", after: null, time: true });
    expect(metaOf({ ...APPROVE, detail: null, since_lead: "sent", since })).toEqual({
      before: "sent ",
      after: null,
      time: true,
    });
    expect(metaOf({ ...APPROVE, detail: "after 0:58 · nothing more is spent", since })).toEqual({
      before: null,
      after: " · after 0:58 · nothing more is spent",
      time: true,
    });
    expect(metaOf({ ...APPROVE, detail: null, since })).toEqual({
      before: null,
      after: null,
      time: true,
    });
    // Running: the timer beside the line is the time.
    expect(metaOf({ ...APPROVE, state: "running", detail: "3 runs", since })).toEqual({
      before: "3 runs",
      after: null,
      time: false,
    });
  });

  it("gives a row the button's label when the step is yours, and where an archived one was", () => {
    expect(rowWords(APPROVE, false)).toBe("Approve the behaviour");
    expect(needsYou(APPROVE)).toBe(true);
    // No-break spaces bind the · and "at Approve" (principle 7).
    expect(rowWords(WAIT, true)).toBe("Waiting on Sofia\u00a0·\u00a0at\u00a0Approve");
    const stop = stageAt({
      step: "understand",
      state: "running",
      label: "LOGIQ is reading the request",
      action: act("Stop LOGIQ", { kind: "stop", primary: true }),
    });
    expect(needsYou(stop)).toBe(false);
  });

  it("announces the next step, or the line", () => {
    expect(announceOf(APPROVE)).toBe("Now: Approve the behaviour");
    expect(announceOf(WAIT)).toBe("Waiting on Sofia");
  });

  it("builds PACTIQ's client-side stage: the next version, at Contract, with no button", () => {
    const building = buildingStage(1);
    expect(building).toMatchObject({
      step: "contract",
      state: "running",
      label: "PACTIQ is building contract v2",
      agent: "PACTIQ",
      action: null,
    });
    expect(building.steps.map((s) => s.state)).toEqual(["done", "done", "done", "current"]);
    expect(buildingStage(null).label).toBe("PACTIQ is building contract v1");
  });
});
