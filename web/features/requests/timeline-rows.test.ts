// The Timeline's rows, on its scenes (test/timeline-scenes.ts): stages
// replace their status events, one person's messages inside a minute fold, empty findings and
// `explored` are left out, and each stage says where its time went.
import { describe, expect, it } from "vitest";
import { scene } from "@/test/timeline-scenes";
import { splitLatest, timelineRows, type TimelineRow } from "./timeline-rows";
import { must } from "@/test/timeline-build";

const words = (r: TimelineRow) =>
  (r.kind === "event"
    ? r.text
    : r.kind === "stage"
      ? `[${r.stage.status}] ${r.detail}`
      : `<${r.step.label}>`
  ).replaceAll("\u00a0", " ");

function rowsOf(name: Parameters<typeof scene>[0]) {
  const { events, steps } = scene(name);
  return timelineRows(events, steps);
}

describe("the Timeline's rows", () => {
  it("lists events, stages and steps newest first, a step first at its moment", () => {
    expect(rowsOf("failed").map(words)).toEqual([
      "<PROTOLAB didn't finish>",
      "[in_business_review] 11 min 34 s simulating · 7 h 54 min stopped after PROTOLAB didn't finish, waiting on someone to try again · after Impact mapped and Risk assessed",
      "LOGIQ found: No code system is connected, so the impact isn't mapped",
      "[exploring] nothing new to read",
      "4 messages from Sofia Lindqvist",
      "[awaiting_answers] waiting on answers from Sofia Lindqvist · PROTOLAB found a guess that moves an output",
      "<PROTOLAB simulated>",
      "[in_business_review] PROTOLAB simulated the whole time · after Impact mapped and Risk assessed",
      "[exploring] ",
      "4 messages from Sofia Lindqvist",
      "[awaiting_answers] waiting on answers from Sofia Lindqvist · after Needs clarification",
      "PACTIQ found: Risk is 1 · Very Low, provisional.",
      "<LOGIQ read the request>",
      "[understanding] ",
      "Sofia Lindqvist raised the request",
    ]);
  });

  it("marks a stage that waited on people, and names the agent that worked in one that didn't", () => {
    const stages = rowsOf("failed").filter((r) => r.kind === "stage");
    expect(stages.map((s) => [s.stage.status, s.waiting, s.agent])).toEqual([
      ["in_business_review", true, "PROTOLAB"],
      ["exploring", false, "LOGIQ"],
      ["awaiting_answers", true, "LOGIQ"],
      ["in_business_review", false, "PROTOLAB"],
      ["exploring", false, "LOGIQ"],
      ["awaiting_answers", true, "LOGIQ"],
      ["understanding", false, "LOGIQ"],
    ]);
  });

  it("names departments and people waited on, signatures, approvals and reminders", () => {
    const all = rowsOf("waits").map(words);
    expect(all).toContain(
      "[awaiting_approvals] waiting on Sales Ops and Finance to sign the contract",
    );
    expect(all).toContain(
      "[awaiting_answers] waiting on answers from Sofia Lindqvist, Sales Ops and Finance · PROTOLAB found a guess that moves an output",
    );
    expect(all).toContain(
      "[in_business_review] 8 min 10 s simulating · 15 h 12 min waiting on Sofia Lindqvist to approve the behaviour",
    );
    expect(all).toContain("Sofia Lindqvist asked Finance about D7");
    expect(all).toContain("Sofia Lindqvist sent a reminder about D6");
    // A message on its own, and a burst of five inside a minute.
    expect(all).toContain("Message from Sofia Lindqvist");
    expect(all).toContain("5 messages from Sofia Lindqvist");
  });

  it("folds messages only from one person inside a minute of the last", () => {
    const { events, steps } = scene("failed");
    const late = {
      ...must(events.find((e) => e.type === "message")),
      id: 999,
      at: "2026-11-24T21:54:30Z",
    };
    const rows = timelineRows([...events, late], steps).map(words);
    expect(rows.filter((r) => /^(\d+ messages|Message) from Sofia/.test(r))).toEqual([
      "4 messages from Sofia Lindqvist",
      "Message from Sofia Lindqvist",
      "4 messages from Sofia Lindqvist",
    ]);
  });

  it("leaves out a stage's reason when another row at that moment already says it", () => {
    const { events, steps } = scene("waits");
    const superseded = must(events.find((e) => e.type === "contract_superseded"));
    const move = must(events.find((e) => e.type === "status_changed" && e.at === superseded.at));
    move.reason = "Sales Ops and Finance hadn't approved D6";
    const stage = timelineRows(events, steps).find(
      (r) => r.kind === "stage" && r.stage.event_id === move.id,
    );
    expect(stage && words(stage)).not.toMatch(/hadn't approved/);
  });

  it("drops a failure event the failed step already shows, and names who stopped a step", () => {
    const { events, steps } = scene("failed");
    const sim = must(steps.steps[0]);
    const failed = {
      ...must(events[0]),
      id: 500,
      type: "run_failed",
      at: must(sim.ended_at),
      actor: { kind: "agent" as const, id: "agent:PROTOLAB@0.7.0", name: "PROTOLAB", role: null },
    };
    const cancel = { ...must(events[0]), id: 501, type: "run_cancelled", at: must(sim.ended_at) };
    const stopped = {
      ...steps,
      steps: [{ ...sim, error_kind: "cancelled" }, ...steps.steps.slice(1)],
    };
    const rows = timelineRows([...events, failed, cancel], stopped);
    expect(rows.map(words)).not.toContain("PROTOLAB didn't finish");
    expect(rows.find((r) => r.kind === "step")).toMatchObject({ stoppedBy: "Sofia Lindqvist" });
  });

  it("keeps the latest five events and stages, each step with them, the rest counted without steps", () => {
    const { latest, earlier, earlierEvents } = splitLatest(rowsOf("failed"), 5);
    expect(latest.map((r) => r.kind)).toEqual([
      "step",
      "stage",
      "event",
      "stage",
      "event",
      "stage",
      "step",
    ]);
    expect(earlier).toHaveLength(8);
    expect(earlierEvents).toBe(7);
    expect(splitLatest(rowsOf("failed"), 50).earlierEvents).toBe(0);
  });

  it("says an archived stage is archived in place of its wait, with no Clock or band", () => {
    const { events, steps } = scene("failed");
    const stages = steps.stages.map((s) =>
      s.ended_at === null ? { ...s, archived: true, waiting_on: null, stopped_seconds: 0 } : s,
    );
    const open = timelineRows(events, { ...steps, stages }).find(
      (r) => r.kind === "stage" && r.stage.ended_at === null,
    );
    expect(open && words(open)).toBe(
      "[in_business_review] 11 min 34 s simulating · archived · after Impact mapped and Risk assessed",
    );
    expect(open).toMatchObject({ waiting: false });
    const idle = { ...must(stages.at(-1)), work_seconds: 0 };
    const row = timelineRows([], { steps: [], stages: [idle] })[0];
    expect(row && words(row)).toBe(
      "[in_business_review] archived · after Impact mapped and Risk assessed",
    );
  });

  it("has no rows for a request where nothing has happened", () => {
    expect(rowsOf("empty")).toEqual([]);
  });
});
