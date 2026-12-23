import { describe, expect, it } from "vitest";
import {
  lineList,
  newText,
  newUnder,
  stepsLabel,
  todayText,
  whereText,
  type PathRowData,
} from "./flow-path-words";
import { citeFile, linesText, ruleStepId } from "./flow-rule";

const row = (o: Partial<PathRowData>): PathRowData => ({
  ref: null,
  name: "get_lyrics",
  file: "lyrics_extractor/lyrics.py",
  lines: [165, 195],
  depth: 0,
  called_at: [],
  today: "entry",
  after: "same",
  changed_at: [],
  takes: [],
  defined: true,
  reads: [],
  rule_steps: { today: [], after: [] },
  ...o,
});

describe("the code path's words", () => {
  it("names the rule steps a row links to, as ranges", () => {
    expect(stepsLabel([])).toBeNull();
    expect(stepsLabel([1])).toBe("Rule step 1");
    expect(stepsLabel([4, 2, 3, 2])).toBe("Rule steps 2–4");
    expect(stepsLabel([1, 3, 4])).toBe("Rule steps 1, 3–4");
  });

  it("says where a function lives, or that the draft's new step isn't in the code yet", () => {
    expect(whereText(row({}))).toBe("lyrics.py L165–L195");
    expect(whereText(row({ lines: [139, 139] }))).toBe("lyrics.py L139");
    expect(whereText(row({ defined: false }))).toBe("Not in the code yet");
    expect(whereText(row({ file: null, lines: null }))).toBeNull();
  });

  it("says what each row does today", () => {
    expect(todayText(row({}))).toBe("Where the path starts.");
    expect(todayText(row({ today: "called", called_at: [174, 177] }))).toBe(
      "Called at L174 and L177.",
    );
    expect(todayText(row({ today: "called" }))).toBe("Called by the step above.");
    expect(todayText(row({ today: "absent" }))).toBe("Doesn't exist today");
  });

  it("says a new step is called by the draft, which a developer writes when it isn't defined", () => {
    expect(newText(row({ after: "new", defined: false, called_at: [179] }))).toBe(
      "Called at L179 by the draft, which doesn't define it: a developer writes it.",
    );
    expect(newText(row({ after: "new", changed_at: [180, 182] }))).toBe(
      "Added by the draft at L180 and L182.",
    );
  });

  it("finds the new steps one level under a changed row, up to its next sibling", () => {
    const rows = [
      row({ after: "changed" }),
      row({ name: "a", depth: 1, after: "new" }),
      row({ name: "b", depth: 2, after: "new" }),
      row({ name: "c", depth: 1, after: "same" }),
      row({ name: "d", depth: 0, after: "new" }),
    ];
    expect(newUnder(rows, 0).map((r) => r.name)).toEqual(["a"]);
    expect(newUnder(rows, 9)).toEqual([]);
    expect(lineList([1, 2, 3])).toBe("L1, L2 and L3");
  });

  it("gives cites as line numbers, the file apart, and each step an id", () => {
    expect(linesText([139, 147])).toBe("L139–L147");
    expect(linesText([])).toBe("");
    expect(citeFile("lyrics_extractor/lyrics.py#get_lyrics")).toBe("lyrics.py");
    expect(citeFile("REV01.Net Price")).toBeNull();
    expect(ruleStepId("erp", "after", 2)).toBe("rule-erp-a2");
  });
});
