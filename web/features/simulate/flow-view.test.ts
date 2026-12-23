import { describe, expect, it } from "vitest";
import {
  codeLede,
  exercising,
  isAssumed,
  pickedRun,
  ruleLede,
  valueWords,
  viewOf,
} from "./flow-view";
import type { SystemPath } from "./schemas";

const lines = (ref: string) => [{ text: "x", cites: [{ ref, lines: [1, 2] }] }];

describe("how the change flows: its words", () => {
  it("keeps the view in the URL, The rule unless it says code (an old flow=today too)", () => {
    expect(viewOf("code")).toBe("code");
    expect(viewOf(null)).toBe("rule");
    expect(viewOf("today")).toBe("rule");
  });

  it("names the picked run: by system on two-run rows, else the canonical one", () => {
    expect(pickedRun(undefined, ["erp"])).toBe("the picked run");
    expect(pickedRun({ canonical: 0, runs: [{}, {}] }, ["erp"])).toBe("run 1");
    expect(pickedRun({ canonical: null, runs: [{}, {}] }, ["erp"])).toBe("the picked run");
    const twoRun = { canonical: null, runs: [{ picked_for: ["erp"] }, { picked_for: ["ana"] }] };
    expect(pickedRun(twoRun, ["ana"])).toBe("run 2");
    expect(pickedRun(twoRun, ["erp", "ana"])).toBe("each system's picked run");
  });

  it("names the cited file once in the rule's lede", () => {
    const one = ruleLede("run 1", [
      { label: "PyLyrics", today: lines("a/lyrics.py#f"), after: lines("a/lyrics.py#g") },
    ]);
    expect(one.text).toMatch(
      /In run 1's words for the code it ran in PyLyrics; line numbers are in $/,
    );
    expect(one.code).toBe("a/lyrics.py");
    const two = ruleLede("run 1", [
      { label: "A", today: lines("a/x.py#f"), after: [] },
      { label: "B", today: lines("b/y.py#f"), after: [] },
    ]);
    expect(two.text).toMatch(/in A and B; line numbers are in each system's cited file\.$/);
    expect(ruleLede("run 2", [{ label: "Plan", today: [], after: [] }]).code).toBeNull();
  });

  it("names the commit in the code path's lede, or each system's", () => {
    const path = (commit: string) => ({ commit }) as SystemPath;
    expect(codeLede("run 1", [path("453686c")])).toMatchObject({
      code: "453686c",
      tail: " and run 1's draft.",
    });
    expect(codeLede("run 1", [path("a"), path("b")]).text).toMatch(/at each system's commit/);
  });

  it("finds assumed params, and says their values in words", () => {
    expect(isAssumed({ name: "p", value: 1, source: { assumed: [1] } })).toBe(true);
    expect(isAssumed({ name: "p", value: 1, source: { decision: "D1" } })).toBe(false);
    expect(valueWords(["India", "Nepal"])).toBe("India and Nepal");
    expect(valueWords(true)).toBe("Yes");
    expect(valueWords(null)).toBe("Not set");
    expect(valueWords(5)).toBe("5");
    expect(valueWords({ a: 1 })).toBe('{"a":1}');
    expect(exercising([{ id: "S1", exercises: ["p"] }, { id: "S2" }], "p")).toEqual(["S1"]);
  });
});
