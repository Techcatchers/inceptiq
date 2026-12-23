import { describe, expect, it } from "vitest";
import { simWorld, simulation } from "@/test/simulate-api";
import {
  baselinesOf,
  contractName,
  leftOutWords,
  ownScenarios,
  signedFigures,
  summaryLine,
  tallyOf,
  wasIn,
} from "./inherited";
import { CrSimulation } from "./schemas";

const sim = (over: Parameters<typeof simWorld>[0] = {}) =>
  CrSimulation.parse(simulation(simWorld({ inherited: "mixed", ...over })));

describe("inherited cases", () => {
  it("groups each baseline's cases in the design's order: not explained, explained, the same", () => {
    const [b, more] = baselinesOf(sim());
    expect(more).toBeUndefined();
    expect(b?.name).toBe("CR-1042's contract v2");
    expect(b?.anchor).toBe("inherited-CR-1042-v2");
    expect(b?.unexplained.map((s) => s.id)).toEqual(["I-04"]);
    expect(b?.explained.map((s) => s.id)).toEqual(["I-03"]);
    expect(b?.same.map((s) => s.id)).toEqual(["I-01", "I-02"]);
    expect(b?.leftOut.map((x) => x.signed_id)).toEqual(["S9", "S10"]);
  });

  it("keeps them out of the request's own scenarios", () => {
    const own = ownScenarios(sim()).map((s) => s.id);
    expect(own).not.toContain("I-01");
    expect(own).toContain("S1");
  });

  it("words the run summary's line and the tally from the counts, the exception first", () => {
    const [b] = baselinesOf(sim());
    if (!b) throw new Error("no baseline");
    expect(summaryLine(b)).toEqual({
      lead: "4 cases from CR-1042's contract v2:",
      rest: "2 the same, 2 changed, and 1 of those not explained by this request's decisions · 2 left out",
    });
    expect(tallyOf(b).map((t) => `${String(t.count)} ${t.words}`)).toEqual([
      "1 not explained",
      "1 changed, explained",
      "2 the same",
      "2 left out",
    ]);
  });

  it("shows a card with only the cases left out when none could run", () => {
    const [b] = baselinesOf(sim({ inherited: "left-only" }));
    if (!b) throw new Error("no baseline");
    expect(b.name).toBe("CR-1042's contract v2");
    expect(b.systems).toEqual(["ERPNext"]);
    expect(b.signedBy).toEqual(["Finance", "Sales Operations"]);
    expect(summaryLine(b)).toEqual({ lead: "From CR-1042's contract v2:", rest: "2 left out" });
  });

  it("drops a baseline none of whose cases ran or were left out", () => {
    const s = sim();
    expect(baselinesOf({ ...s, scenarios: [], inherited_left_out: [] })).toEqual([]);
  });

  it("puts a case with no figure in its own group", () => {
    const base = sim();
    const open = {
      ...base,
      scenarios: base.scenarios.map((s) =>
        s.id === "I-01" && s.inherited ? { ...s, inherited: { ...s.inherited, result: null } } : s,
      ),
    };
    const [b] = baselinesOf(open);
    if (!b) throw new Error("no baseline");
    expect(b.open.map((s) => s.id)).toEqual(["I-01"]);
    expect(summaryLine(b).rest).toContain("1 not compared");
  });

  it("words why a case was left out, naming a moved field", () => {
    expect(leftOutWords("schema_moved: credit_posted_on")).toEqual({
      field: "credit_posted_on",
      text: "",
    });
    expect(leftOutWords("outputs_gone").text).toBe("It shares no output with this change.");
    expect(leftOutWords("no_record").text).toMatch(/^Its record wasn't stored/);
    expect(leftOutWords("cap").text).toMatch(/at most 20/);
    expect(leftOutWords("something new").text).toBe("something new");
  });

  it("formats what was signed with the simulation's units", () => {
    const s = sim();
    expect(signedFigures(s, { net_total_cents: 47025, discount_cents: 2475 })).toEqual([
      { system: null, label: "Net total", text: "$470.25" },
      { system: null, label: "Discount", text: "$24.75" },
    ]);
    expect(signedFigures(s, {})).toEqual([{ system: null, text: "–" }]);
  });

  it("names contracts and where a case was", () => {
    expect(contractName("CR-1042", 2)).toBe("CR-1042's contract v2");
    expect(wasIn("S3", "CR-1042", 2)).toBe("Was S3 in CR-1042 v2");
  });
});
