import { describe, expect, it } from "vitest";
import { simulation, simWorld, type SimWorld } from "@/test/simulate-api";
import { checkLines, heldWords, nextWords, reasonOf, runRow } from "./run-failed";
import { CrSimulation } from "./schemas";

describe("reasonOf", () => {
  it("names an expired model sign-in instead of the kind", () => {
    expect(reasonOf({ state: "error", error_kind: "model_auth" })).toMatch(
      /sign-in to its AI models has expired/,
    );
  });

  it("words the frame and runs failures, and a frame's provider error", () => {
    expect(reasonOf({ state: "schema_invalid", error_kind: "frame_invalid" })).toMatch(
      /record definition didn't pass/,
    );
    expect(reasonOf({ state: "error", error_kind: "runs_failed" })).toBe(
      "None of PROTOLAB's runs finished.",
    );
    expect(reasonOf({ state: "error", error_kind: "frame:Timeout" })).toBe(
      "A model didn't answer.",
    );
  });

  it("falls back to the kind itself", () => {
    expect(reasonOf({ state: "error", error_kind: "sandbox_unavailable" })).toBe(
      "It stopped with “sandbox unavailable”.",
    );
  });
});

describe("a simulation that didn't hold", () => {
  const sim = (world: Partial<SimWorld>) =>
    CrSimulation.parse(simulation({ ...simWorld(), ...world }));

  it("says why, by the API's reason", () => {
    expect(heldWords(sim({ state: "unheld" }))).toBe(
      "Only 1 of PROTOLAB's 3 runs finished, so its figures can't be checked against another run. No result is shown, and nothing goes into the contract.",
    );
    expect(heldWords(sim({ state: "unheld-agree" }))).toBe(
      "All 3 runs finished, but they agree on none of the 6 scenarios, so no reading can be trusted. No result is shown, and nothing goes into the contract.",
    );
    const s = sim({ state: "unheld" });
    const two = { ...s, runs: s.runs.slice(0, 2) };
    expect(heldWords(two)).toMatch(
      /^Neither of PROTOLAB's two runs passed its checks for ERPNext, uat-db and IQ Revenue Plan/,
    );
    const ok = (r: (typeof s.runs)[number]) => ({ ...r, ok: true, failure: null });
    const [first, second] = two.runs;
    if (!first || !second) throw new Error("two runs");
    expect(heldWords({ ...two, runs: [ok(first), second] })).toMatch(
      /^Only one of PROTOLAB's two runs passed its checks for .*, and its result was left out/,
    );
    expect(heldWords({ ...two, runs: two.runs.map((r) => ok(r)) })).toMatch(
      /^Both of PROTOLAB's runs passed for .*, but they disagreed, and nobody chose between them/,
    );
    const none = { ...s, runs: s.runs.map((r) => ({ ...r, ok: false })) };
    expect(heldWords(none)).toBe(
      "None of PROTOLAB's 3 runs passed every check, so there's nothing to show. No result is shown, and nothing goes into the contract.",
    );
  });

  it("words each run by its failure: a class, a refusal, a model, and one that ran", () => {
    const s = sim({ state: "unheld" });
    expect(runRow(s, 0)).toEqual({
      status: "Didn't finish",
      sentence:
        "Today's code stopped with an error on every record it was given: it looked up a field the record doesn't have.",
      meta: [{ text: "Today's code" }, { text: "8 of 8 records" }, { text: "", code: "KeyError" }],
    });
    expect(runRow(s, 1)).toEqual({
      status: "Refused before it ran",
      sentence: "Today's code read an object the change proposes, which doesn't exist today.",
      meta: [{ text: "Today's code" }, { text: "reads proposed", code: "loyalty_tier.customer" }],
    });
    expect(runRow(s, 2).sentence).toBe(
      "It ran on all 6 scenarios. With no second run to compare it with, its figures aren't shown.",
    );
    const fail = (failure: object) => {
      const runs = s.runs.map((r, i) =>
        i === 0 ? { ...r, failure: { ...r.failure, ...failure } } : r,
      );
      return runRow({ ...s, runs } as typeof s, 0);
    };
    expect(fail({ half: "to_be", records: 3, error_class: "ZeroDivisionError" }).sentence).toBe(
      "The changed code stopped with an error on 3 of 8 records: it divided by zero.",
    );
    expect(fail({ half: null, error_class: "TypeError" }).sentence).toMatch(
      /^Its code stopped .*: it used a value of the wrong kind\.$/,
    );
    expect(fail({ error_class: "RecursionError" }).sentence).toMatch(
      /: it raised RecursionError\.$/,
    );
    expect(fail({ check: "trace", words: "Its trace didn't reach what it cites" }).sentence).toBe(
      "Its trace didn't reach what it cites.",
    );
    expect(fail({ kind: "provider_error" })).toMatchObject({
      sentence: "The model didn't answer, after its retry.",
    });
    expect(fail({ kind: "cites", words: "Its cites didn't hold, after its retry" }).sentence).toBe(
      "Its cites didn't hold, after its retry.",
    );
    const none = { ...s, runs: s.runs.map((r, i) => (i === 0 ? { ...r, failure: null } : r)) };
    expect(runRow(none, 0).sentence).toBe("It failed a check, after its retry.");
  });

  it("says which run the others disagreed with, when all of them ran", () => {
    const s = sim({ state: "unheld-agree" });
    expect(runRow(s, 0).sentence).toBe(
      "It ran on all 6 scenarios, and no other run agreed with it on any.",
    );
    expect(runRow(s, 2).sentence).toBe(
      "It ran on all 6 scenarios, and gave another result from Run 1 on each.",
    );
  });

  it("says what Run again does, or who may run it, with the decisions in force", () => {
    const s = sim({ state: "unheld" });
    expect(nextWords(s, "Sofia Lindqvist")).toBe(
      "Run again writes all three runs afresh. The 2 decisions you've answered stay as they are.",
    );
    expect(nextWords({ ...s, can_rerun: false }, "Sofia Lindqvist")).toBe(
      "Sofia Lindqvist, who raised this request, or an admin can run it again. The 2 answered decisions stay as they are.",
    );
    const one = { ...s, params: s.params.filter((p) => p.source.decision !== "D2") };
    expect(nextWords(one, "Sofia")).toMatch(/The 1 decision you've answered stays as it is\.$/);
    expect(nextWords({ ...one, can_rerun: false }, "Sofia")).toMatch(
      /The 1 answered decision stays as it is\.$/,
    );
    expect(nextWords({ ...s, params: [] }, "Sofia")).toBe(
      "Run again writes all three runs afresh.",
    );
  });

  it("lists what the checks said, per failed run, then the frame's refusals", () => {
    const s = sim({ state: "unheld" });
    expect(checkLines({ ...s, refusals: ["param x has no source"] })).toEqual([
      "Run 1 · erp: A call failed, or its trace or figures didn't hold, after its retry",
      "Run 2 · Its reply wasn't in the shape asked for, after its retry",
      "PROTOLAB's frame · param x has no source",
    ]);
  });

  it("tells two runs that both passed apart from a run with no second (CR-1075's SIM-0077)", () => {
    const s = sim({ state: "unheld" });
    const ok = (r: (typeof s.runs)[number]) => ({ ...r, ok: true, failure: null });
    const both = { ...s, runs: s.runs.slice(0, 2).map((r) => ok(r)) };
    expect(runRow(both, 0).sentence).toBe(
      "It ran on all 6 scenarios, and Run 2 read them differently. Nobody chose between them.",
    );
    expect(runRow(both, 1).sentence).toMatch(/and Run 1 read them differently/);
  });
});
