// QA for CR-1063's long figures: formatFigure's edge cases, and figures that differ
// but round alike, wherever the UI says the runs differ. `it.fails` marks a defect found in QA
// (the expected behaviour, failing today); each names its evidence.
import { describe, expect, it } from "vitest";
import { outputFigure } from "@/features/contract/helpers";
import { readingFigure } from "@/features/requests/question-words";
import { apart, formatFigure, formatValue } from "@/lib/numbers";
import { simulation, simWorld } from "@/test/simulate-api";
import { cellsOf, figures, runValues, whyOf } from "./helpers";
import { CrSimulation, type Cell } from "./schemas";
import { runFigures } from "./two-runs";

const U = "units";

describe("formatFigure's edge cases", () => {
  it("rounds negatives and keeps their exact value", () => {
    expect(formatFigure("-791.4933282548091068274123968", U)).toEqual({
      text: "-791.49 units",
      exact: "-791.4933282548091068274123968 units",
    });
  });

  it("reads -0 and a rounded negative zero as 0", () => {
    expect(formatFigure("-0", U)).toEqual({ text: "0 units" });
    expect(formatFigure("-0.0000", U)).toEqual({ text: "0 units" });
  });

  it("keeps three significant digits on a tiny value, whatever its length", () => {
    expect(formatFigure("1E-30", U).text).toBe("0.000000000000000000000000000001 units");
    expect(formatFigure("1.23456789E-30", U)).toEqual({
      text: "0.00000000000000000000000000000123 units",
      exact: "0.00000000000000000000000000000123456789 units",
    });
  });

  it("groups a huge value in full: 1E+30 and 40 digits", () => {
    expect(formatFigure("1E+30", U).text).toBe("1,000,000,000,000,000,000,000,000,000,000 units");
    const forty = "1234567890123456789012345678901234567890";
    expect(formatFigure(forty, U).text).toBe(
      "1,234,567,890,123,456,789,012,345,678,901,234,567,890 units",
    );
    expect(formatFigure(forty, U).exact).toBeUndefined();
  });

  it("drops trailing zeros, with nothing to show on hover", () => {
    // Grouped from five digits ("min2"): 4066 isn't grouped.
    expect(formatFigure("4066.00", U)).toEqual({ text: "4066 units" });
    expect(formatFigure("0.50", U)).toEqual({ text: "0.5 units" });
  });

  it("rounds up across a boundary and keeps the exact", () => {
    expect(formatFigure("99.999", U)).toEqual({ text: "100 units", exact: "99.999 units" });
  });

  it("shows NaN, Infinity and a leading + as text, never as a number", () => {
    expect(formatFigure("NaN", U)).toEqual({ text: "NaN units" });
    expect(formatFigure("Infinity", U)).toEqual({ text: "Infinity units" });
    expect(formatFigure("+5.123456", U)).toEqual({ text: "+5.123456 units" });
    expect(formatFigure(Number.NaN, U)).toEqual({ text: "NaN units" });
  });

  it("formats a JSON number as its string does", () => {
    expect(formatFigure(791.4933282548091, U)).toEqual(formatFigure("791.4933282548091", U));
    expect(formatFigure(1e-7, U)).toEqual({ text: "0.0000001 units" });
    expect(formatFigure(1e21, U).text).toBe("1,000,000,000,000,000,000,000 units");
  });

  it("formats money from integer cents in any ISO currency, negatives too", () => {
    expect(formatFigure(-406600, "USD cents")).toEqual({ text: "-$4,066.00" });
    expect(formatFigure("406600", "EUR cents")).toEqual({ text: "€4,066.00" });
    expect(formatFigure("4066.00", "USD")).toEqual({ text: "4066.00 USD" });
  });

  it("rounds a percentage unit like any other", () => {
    expect(formatFigure("8.254999", "%")).toEqual({ text: "8.25 %", exact: "8.254999 %" });
  });

  it("leaves IDs and codes alone", () => {
    expect(formatFigure("C-0418", U)).toEqual({ text: "C-0418 units" });
    expect(formatFigure("02134", U)).toEqual({ text: "02134 units" });
    expect(formatFigure("1e5")).toEqual({ text: "1e5" }); // no unit: as text
  });

  // Defect QA-5 (minor), fixed: past Intl's 100-decimal cap the hover claimed "exactly 0" while the
  // cell drew the full 100-plus digits.
  it("never shows an exact value of 0 for a value that isn't 0", () => {
    const f = formatFigure("1.5E-101", U);
    expect(f.exact).not.toBe("0 units");
  });

  // Defect QA-5 (minor), fixed: a Decimal past double range read "∞".
  it("never draws a finite Decimal as infinity", () => {
    expect(formatFigure("1E+400", U).text).not.toContain("∞");
  });

  // Defect QA-4 (minor), fixed: a long non-integer in cents was drawn raw, every digit and the
  // unit's words, never rounded or shown as money.
  it("rounds a long non-integer in cents for display", () => {
    expect(formatFigure("98765.4933282548091068274123968", "USD cents").text.length).toBeLessThan(
      20,
    );
  });

  // Defect QA-4 (minor), fixed: a long decimal with no unit was drawn raw, so the long-figure fix
  // skipped every unitless output. A simulation output is rounded (`output`); a rule param with no
  // unit stays as written ("0.0825").
  it("rounds a long decimal with no unit for display, on an output", () => {
    expect(
      formatFigure("0.01825741858350553711523232609", null, { output: true }).exact,
    ).toBeDefined();
    expect(formatFigure("0.0825").text).toBe("0.0825");
  });
});

/** CR-1061's simulation with its money outputs as long decimals in units, two values per cell
 * that differ only past the second decimal. */
const NEAR = "791.4933282548091068274123968";
const OTHER = "791.4911111111111111111111111";
function nearSim(two: boolean) {
  const sim = CrSimulation.parse(simulation(simWorld(two ? { twoRun: "ok" } : {})));
  const as = (o: Cell["to_be"], v: string) =>
    o && Object.fromEntries(Object.keys(o).map((k) => [k, v]));
  return {
    ...sim,
    outputs: sim.outputs.map((o) => ({ ...o, type: "decimal" as const, unit: U })),
    cells: sim.cells.map((c) => ({
      ...c,
      as_is: as(c.as_is, NEAR),
      to_be: as(c.to_be, NEAR),
      dissent: c.dissent?.map((d) => ({
        ...d,
        as_is: as(d.as_is, OTHER),
        to_be: as(d.to_be, OTHER),
      })),
    })),
  } satisfies CrSimulation;
}

describe("runs that differ but round alike", () => {
  const sim = nearSim(false);
  const s7 = cellsOf(sim, sim.cells, "S7");
  const dissenting = s7.find((c) => c.dissent?.length);

  it("has a dissenting cell in the fixture", () => {
    expect(dissenting?.dissent?.length).toBeGreaterThan(0);
  });

  it("splits two systems that only round alike (Today and After)", () => {
    const split = sim.cells.map((c) =>
      c.scenario === "S1" && c.system === "ana" ? { ...c, to_be: { net_total_cents: OTHER } } : c,
    );
    const after = figures(sim, split, "S1").after.filter((a) => a.label === "Net total");
    expect(after.map((a) => a.system)).toEqual(["ERPNext", "IQ Revenue Plan"]);
  });

  // Changed with the review: figures compared that would read alike
  // show their exact values outright, not only on hover.
  it("reads two two-run figures apart, so the close-call line tells them apart", () => {
    const two = nearSim(true);
    const call = two.cells.find((c) => c.dissent?.length);
    if (!call) throw new Error("no two-run dissent in the fixture");
    const [one] = runFigures(two, call, 1);
    const [other] = runFigures(two, call, 2);
    expect([one?.text, other?.text].sort()).toEqual([`${OTHER} units`, `${NEAR} units`]);
  });

  // Defect QA-1 (major), fixed: Show runs' table (k = 3) drew each run's figure as rounded text with no
  // exact value, and underlines a run only when its text differs from Run 1's: a dissenting run
  // reads the same as the others, not underlined, under "2/3 agree".
  it("Show runs' figures tell a dissenting run apart", () => {
    if (!dissenting) throw new Error("no dissent");
    const values = runValues(sim, dissenting);
    expect(new Set(values).size).toBeGreaterThan(1);
  });

  // Defect QA-1 (major), fixed: the Runs mark's why ("Run 3 gave 791.49 units for …") names the same
  // figure After shows.
  it("the why names a figure different from the one After shows", () => {
    const f = figures(sim, sim.cells, "S7");
    const why = whyOf(sim, dissenting, f.mark) ?? "";
    const shown = f.after.find((a) => a.label === "Net total")?.text ?? "";
    expect(why).not.toContain(`Net total ${shown}`);
  });

  // Defect QA-2 (major), fixed: the Contract's Left out card drew each run's figure through
  // outputText (rounded, no exact), so two runs left out for disagreeing read the same. It now
  // compares them through `apart` (features/contract/components/long-figures.test.tsx renders it).
  it("the Contract's left-out runs read apart", () => {
    const [a, b] = apart([
      outputFigure("net_total_cents", { net_total_cents: NEAR }, sim),
      outputFigure("net_total_cents", { net_total_cents: OTHER }, sim),
    ]);
    expect(a?.text).not.toBe(b?.text);
  });

  it("the Contract's scenarios table keeps the exact value (ExactValue)", () => {
    expect(outputFigure("net_total_cents", { net_total_cents: NEAR }, sim).exact).toBe(
      `${NEAR} units`,
    );
  });

  // Defect QA-3 (major), fixed: a close call's or guess's options (RuleOptions) word each reading through
  // formatValue: two readings that differ past the second decimal read the same, with no exact.
  it("a close call's two readings read apart", () => {
    const priced = (figure: string) => ({
      figure,
      unit: U,
      cases: [{ scenario: "S3", output: "net_total", figure, unit: U, to_be: true }],
      differ: 1,
      of: 4,
    });
    expect(readingFigure(priced(NEAR))).not.toBe(readingFigure(priced(OTHER)));
  });

  it("formatValue and formatFigure's text agree", () => {
    expect(formatValue(NEAR, U)).toBe(formatFigure(NEAR, U).text);
  });
});
