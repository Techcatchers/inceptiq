import { describe, expect, it } from "vitest";
import { simWorld } from "@/test/simulate-api";
import { simulation } from "@/test/simulate-api";
import { CrSimulation } from "./schemas";
import {
  answerHref,
  chipWords,
  codeRunTag,
  combinedScenarios,
  draftWhose,
  isTwoRun,
  noChangeWords,
  pickOf,
  pickWords,
  runFigures,
  runFiguresText,
  scoreLine,
  sectionIndex,
  systemMark,
  traceLine,
  twoHeadline,
  twoTally,
  unionLine,
  worstMark,
} from "./two-runs";
import { overallWords, sectionPick } from "./eval-words";

const sim = (over: Parameters<typeof simWorld>[0] = {}) =>
  CrSimulation.parse(simulation(simWorld({ twoRun: "ok", ...over })));

describe("two runs' words", () => {
  it("tells a two-run row from a k = 3 one", () => {
    expect(isTwoRun(sim())).toBe(true);
    expect(isTwoRun(sim({ twoRun: undefined }))).toBe(false);
  });

  it("heads the summary from the matrix's counts, leaving one run's cells out", () => {
    expect(twoHeadline(sim())).toBe("Two runs · agree on 15 of 18 results · 1 close call, asked");
    expect(twoHeadline(sim({ twoRun: "refused" }))).toBe(
      "Two runs · agree on 7 of 9 results · 1 close call, asked · ERPNext from one run",
    );
    expect(twoHeadline(sim({ twoRun: "one" }))).toBe(
      "One run, not cross-checked · Run 2 didn't finish",
    );
  });

  it("tallies each mark present, with the close calls' questions", () => {
    expect(twoTally(sim())).toEqual([
      { mark: "agree", label: "15 agree", asked: [] },
      { mark: "differ", label: "1 differs", asked: [] },
      { mark: "close_call", label: "2 in a close call", asked: ["D3"] },
    ]);
    expect(twoTally(sim({ twoRun: "one" })).map((t) => t.label)).toEqual(["18 from one run"]);
  });

  it("says what each run was picked for, never counting an open call's provisional run", () => {
    const s = sim();
    expect(chipWords(s, 1)).toBe("picked for nothing yet");
    expect(chipWords(s, 2)).toBe("picked for ERPNext");
    expect(chipWords(sim({ twoRun: "one" }), 1)).toBe("sets every figure");
    expect(chipWords(sim({ twoRun: "one" }), 2)).toBe("didn't finish");
    // Run 1 writes the frame; only a swap says so.
    const swapped = { ...s, runs: s.runs.map((r) => ({ ...r, wrote_frame: r.n === 2 })) };
    expect(chipWords(swapped, 2)).toBe("picked for ERPNext · wrote the frame");
    expect(chipWords(swapped, 1)).toBe("picked for nothing yet");
  });

  it("names who chose an answered close call", () => {
    const s = sim({ twoRun: "answered" });
    const ana = pickOf(s, "ana");
    if (!ana) throw new Error("pick");
    expect(pickWords(ana).lead).toBe("Run 2 · Sofia Lindqvist chose · D3");
    expect(systemMark(s, ana)).toEqual({
      mark: "close_call",
      text: "Close call · Sofia Lindqvist chose · D3",
    });
    expect(twoHeadline(s)).toBe(
      "Two runs · agree on 15 of 18 results · the evaluator picked Run 2 for ERPNext",
    );
  });

  it("words each pick from the API's verdict, scores and sections", () => {
    const s = sim();
    const erp = pickOf(s, "erp");
    const ana = pickOf(s, "ana");
    if (!erp || !ana) throw new Error("picks");
    expect(pickWords(erp)).toEqual({
      lead: "Run 2 · higher on logic, params and edge cases",
      meta: "scored 11.5 to 7, of 12",
    });
    expect(pickWords(ana)).toEqual({
      lead: "Nothing yet",
      meta: "scored too close to choose · 11 to 10.5, of 12",
    });
    expect(scoreLine(ana)).toBe("11 to 10.5, of 12");
    expect(systemMark(s, erp)).toEqual({ mark: "differ", text: "Runs differ on 1 case" });
    expect(systemMark(s, ana)).toEqual({ mark: "close_call", text: "Close call · asked as D3" });
    expect(draftWhose(ana, "IQ Revenue Plan")).toBe(
      "Run 2's draft for IQ Revenue Plan, until D3 is answered",
    );
    const none = pickOf(sim({ twoRun: "noeval" }), "erp");
    if (!none) throw new Error("pick");
    expect(pickWords(none)).toEqual({ lead: "Nothing yet", meta: "no scores to choose by" });
    expect(pickWords({ ...erp, by: "code" }).lead).toBe(
      "Run 2 · code's choice: both passed every check",
    );
    expect(
      pickWords({
        ...erp,
        by: "answer",
        question: { id: "q", label: "D3", text: "Which?", state: "answered", answer_run: 2 },
        answered_by: { id: "p", display_name: "Mei Tanaka" },
      }).lead,
    ).toBe("Run 2 · Mei Tanaka chose · D3");
  });

  it("labels the code picker's runs by the run each system shows", () => {
    const s = sim();
    expect(codeRunTag(s, "erp", 2)).toBe(" · crosscheck · picked");
    expect(codeRunTag(s, "erp", 1)).toBe(" · workhorse");
    expect(codeRunTag(s, "ana", 2)).toBe(" · crosscheck · until D3");
    expect(codeRunTag(sim({ twoRun: undefined }), "erp", 1)).toBe("");
  });

  it("names whose trace each system's is, and collapses one run everywhere", () => {
    expect(traceLine(sim())).toBe(
      "Run 2's trace for ERPNext · Run 2's for IQ Revenue Plan, until D3 is answered",
    );
    expect(traceLine(sim({ twoRun: "one" }))).toBe("Run 1's trace");
  });

  it("indexes each view's sections, dropping close calls when none is open", () => {
    expect(sectionIndex(sim(), "combined").map((l) => l.label)).toEqual([
      "Summary",
      "Systems",
      "Close calls",
      "Flow",
      "Scenarios",
      "Try",
      "Approve",
    ]);
    expect(sectionIndex(sim({ twoRun: "one" }), "combined").map((l) => l.label)).not.toContain(
      "Close calls",
    );
    expect(sectionIndex(sim(), "evaluation").map((l) => [l.label, l.count])).toEqual([
      ["Summary", undefined],
      ["Scores", undefined],
      ["Systems", 2],
      ["Coverage", undefined],
    ]);
  });

  it("shows the union less a coverage duplicate, and says its make-up", () => {
    const s = sim();
    expect(combinedScenarios(s).map((x) => x.id)).not.toContain("R2-03");
    expect(unionLine(s)).toBe("6 from Run 1 · 2 of Run 2's cases");
  });

  it("marks a scenario by its worst cell", () => {
    const s = sim();
    expect(worstMark(s.cells.filter((c) => c.scenario === "S11"))?.two).toBe("close_call");
    expect(worstMark(s.cells.filter((c) => c.scenario === "S7"))?.two).toBe("differ");
    expect(worstMark(s.cells.filter((c) => c.scenario === "S1"))?.two).toBe("agree");
  });

  it("shows the outputs the API says differ, labelled, and every output when it names none", () => {
    const s = sim();
    const s7 = s.cells.find((c) => c.scenario === "S7" && c.system === "erp");
    if (!s7) throw new Error("cell");
    // Only the second output differs on S7: the net total is the same in both runs.
    expect(s7.differs).toEqual(["discount_cents"]);
    expect(runFigures(s, s7, 1)).toEqual([
      { output: "discount_cents", label: "Discount", text: "$680.00" },
    ]);
    expect(runFiguresText(s, s7, 2)).toBe("Discount $500.00");
    const none = { ...s7, differs: [] };
    // None differ: every declared output, in order (CR-1063's rounded result after its intermediate).
    expect(runFigures(s, none, 2).map((f) => f.output)).toEqual([
      "net_total_cents",
      "discount_cents",
    ]);
  });

  it("lists Approve only when the approve slot renders, and lands Answer on the question card", () => {
    expect(sectionIndex(sim(), "combined", { approve: false }).map((l) => l.label)).not.toContain(
      "Approve",
    );
    expect(answerHref("CR-1061", { id: "q-d3" })).toBe(
      "/requests/?cr=CR-1061&tab=foryou&at=question%3Aq-d3",
    );
  });

  it("says why a system has no change", () => {
    const s = sim();
    expect(noChangeWords(s, { label: "uat-db", roles: ["data_source"] })).toBe(
      "None suggested: uat-db stays as it is.",
    );
    expect(noChangeWords(s, { label: "Ledger", roles: ["consumer"] })).toBe(
      "None suggested. A consumer only reads the rule; it lives in ERPNext and IQ Revenue Plan.",
    );
  });

  it("words the evaluator's overall and each section's pick", () => {
    const overall = sim().evaluation?.overall;
    if (!overall) throw new Error("overall");
    expect(overallWords(overall)).toEqual({
      lead: "Run 2 scored higher",
      score: "35 to 30, of 40",
    });
    expect(sectionPick({ pick: "2", order_flip: false })).toBe("→ Run 2 higher");
    expect(sectionPick({ pick: "tie", order_flip: true })).toBe(
      "Tie · the score changed with the order",
    );
    expect(sectionPick({ pick: "both", order_flip: false })).toBe("Both good");
  });
});
