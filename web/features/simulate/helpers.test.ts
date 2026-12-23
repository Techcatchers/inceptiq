import { describe, expect, it } from "vitest";
import { okSimulation, PROPOSED, ROWS, SYSTEMS } from "@/test/simulate1061";
import { simulation, simWorld } from "@/test/simulate-api";
import { threeDaysAgo } from "@/test/simulate-predraft";
import { signedFigures } from "./inherited";
import {
  afterLabel,
  afterWords,
  apartColumns,
  askedFor,
  cellsOf,
  changes,
  citedLines,
  codeRuns,
  failureWords,
  figures,
  footerLine,
  headline,
  keepsIn,
  keptCount,
  markLabel,
  needOf,
  phaseOf,
  proposedRows,
  runValues,
  shortPath,
  sourceLine,
  structureDrafts,
  tallyItems,
  triedWords,
  whyOf,
} from "./helpers";
import {
  currencyOf,
  fieldLabel,
  formFields,
  inputOf,
  inSignOff,
  parseInput,
  recordOf,
} from "./try-record";
import { CrSimulation, type RecordField } from "./schemas";

/** The value, or a failed test: no non-null assertions. */
function got<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) throw new Error("missing from the fixture");
  return value;
}

/** The fixtures through the boundary's own schema, as the page reads them. */
const read = (over: Parameters<typeof simWorld>[0] = {}) =>
  CrSimulation.parse(simulation(simWorld(over)));
const OK = read();
const system = (id: string) => got(OK.systems.find((s) => s.id === id));

const money: RecordField = { name: "total_cents", type: "int", unit: "USD cents" };
const field = (type: RecordField["type"], extra: Partial<RecordField> = {}): RecordField => ({
  name: "earlier_paid",
  type,
  ...extra,
});

describe("the run summary's words", () => {
  it("counts the scenarios the runs agree on, by majority and split", () => {
    expect(headline(OK)).toBe("PROTOLAB ran 3 times · results agree on 4 of 6 scenarios");
    expect(tallyItems(OK)).toEqual([
      { agreement: "agreed", label: "4 agree 3/3" },
      { agreement: "majority", label: "1 by majority 2/3" },
      { agreement: "disagree", label: "1 the runs disagree on, left out of the contract" },
    ]);
    expect(footerLine(OK)).toBe("SIM-0007 · 132 sandbox calls");
    expect(footerLine({ ...OK, sandbox_calls: 1 })).toBe("SIM-0007 · 1 sandbox call");
  });

  it("drops 'left out' while LOGIQ asks, and names a run that didn't run everywhere", () => {
    const asked = read({ state: "disagree" });
    expect(tallyItems(asked).at(-1)?.label).toBe("1 the runs disagree on");
    const refused = read({ state: "refused" });
    expect(headline(refused)).toBe("PROTOLAB ran 3 times · run 3 didn't run everywhere");
    expect(tallyItems(refused)[0]).toEqual({
      agreement: "partial",
      label: "5 agree among the runs that finished",
    });
    const two = { ...refused, runs: refused.runs.map((r) => ({ ...r, ok: false })) };
    expect(headline(two)).toBe("PROTOLAB ran 3 times · 3 runs didn't run everywhere");
    expect(headline({ ...OK, runs: OK.runs.slice(0, 1), cells: [] })).toMatch(
      /^PROTOLAB ran 1 time/,
    );
    expect(failureWords(["provider_error", "execution"])).toBe("provider error, execution");
    expect(failureWords([])).toBe("it stopped early");
  });

  it("knows the phase: running and failed show the last ok run", () => {
    const running = read({ state: "running" });
    const at = (sim: typeof OK, queued: { stalled: boolean } | null = null) =>
      phaseOf({ sim, lastOk: OK, queued });
    expect(phaseOf({ sim: OK, lastOk: null, queued: null })).toEqual({
      running: false,
      failed: false,
      shown: OK,
      unheld: false,
    });
    expect(at(running)).toEqual({ running: true, failed: false, shown: OK, unheld: false });
    expect(at(read({ state: "error" })).shown).toBe(OK);
    expect(at(read({ state: "no_logic" })).shown).toBeNull();
    // Accepted, not started: running over the last ok run, whatever the API answers meanwhile.
    expect(at(OK, { stalled: false })).toEqual({
      running: true,
      failed: false,
      shown: OK,
      unheld: false,
    });
    // The API says it didn't hold: the tab shows its card, never its results.
    const unheld = { ...OK, held: { held: false, reason: "too_few_runs" as const } };
    expect(phaseOf({ sim: unheld, lastOk: null, queued: null }).unheld).toBe(true);
    // A newer run failed: its error alone, never the older run's didn't-hold card beside it.
    expect(phaseOf({ sim: read({ state: "error" }), lastOk: unheld, queued: null })).toEqual({
      running: false,
      failed: true,
      shown: null,
      unheld: false,
    });
  });

  it("counts kept records", () => {
    expect(keptCount(OK)).toBe(0);
    expect(keptCount(read({ kept: 3 }))).toBe(3);
  });
});

describe("a scenario's figures", () => {
  it("shows one figure for every system, every output named in order, the money from cents", () => {
    const f = figures(OK, OK.cells, "S1");
    expect(f.today.map((x) => [x.system, x.label, x.text])).toEqual([
      [null, "Net total", "$4,280.00"],
      [null, "Discount", "$0.00"],
    ]);
    expect(f.after.map((x) => [x.system, x.label, x.text])).toEqual([
      [null, "Net total", "$4,066.00"],
      [null, "Discount", "$214.00"],
    ]);
    expect(f.unchanged).toBe(false);
    expect(f.mark).toEqual({ agreement: "agreed", votes: 3, ran: 3 });
    expect(f.why).toBeUndefined();
  });

  it("counts any output that moves as a change, not only the one the row shows (CR-1062)", () => {
    const s2 = OK.cells.filter((c) => c.scenario === "S2");
    expect(changes(OK, s2, "S2")).toBe(false);
    const others = OK.outputs.slice(1).map((o) => o.name);
    expect(others.length).toBeGreaterThan(0);
    // Only a later output moves (R2-04's balance check): it changed, the row isn't "unchanged".
    const flagged = s2.map((c) => ({ ...c, to_be: { ...c.to_be, [got(others[0])]: 1 } }));
    expect(changes(OK, flagged, "S2")).toBe(true);
    expect(figures(OK, flagged, "S2").unchanged).toBe(false);
  });

  it("says unchanged, splits by system when they differ, and says why the runs differ", () => {
    expect(figures(OK, OK.cells, "S2").unchanged).toBe(true);
    const s7 = figures(OK, OK.cells, "S7");
    expect(s7.after[0]).toEqual({
      system: null,
      label: "Net total",
      text: "$17,900.00",
      wraps: false,
    });
    // Every declared output, named, in order.
    expect(s7.why).toMatch(
      /^Run 3 gave Net total \$18,220\.00 · Discount \$[\d,.]+ for IQ Revenue Plan$/,
    );
    expect(markLabel(OK, got(s7.mark))).toBe("2/3 agree");
    expect(figures(OK, OK.cells, "S11").why).toBe("No two runs agree for ERPNext");
    const split = OK.cells.map((c) =>
      c.scenario === "S1" && c.system === "ana" ? { ...c, to_be: { net_total_cents: 1 } } : c,
    );
    expect(figures(OK, split, "S1").after).toEqual([
      { system: "ERPNext", label: "Net total", text: "$4,066.00", wraps: false },
      { system: "IQ Revenue Plan", label: "Net total", text: "$0.01", wraps: false },
      { system: "ERPNext", label: "Discount", text: "$214.00", wraps: false },
      { system: "IQ Revenue Plan", label: "Discount", text: "–", wraps: false },
    ]);
    // A text figure (a code) wraps in its column; money, numbers and dates never split.
    const coded = OK.cells.map((c) =>
      c.scenario === "S1" ? { ...c, to_be: { net_total_cents: "plan_b_long_code" } } : c,
    );
    expect(figures(OK, coded, "S1").after[0]).toEqual({
      system: null,
      label: "Net total",
      text: "plan_b_long_code USD cents",
      wraps: true,
    });
    expect(
      figures(OK, coded, "S1")
        .after.slice(1)
        .every((x) => !x.wraps),
    ).toBe(true);
    const refused = read({ state: "refused" });
    const s1 = figures(refused, refused.cells, "S1");
    expect(s1.why).toBe("2 of 3 ran for IQ Revenue Plan");
    expect(whyOf(OK, undefined, undefined)).toBeUndefined();
  });

  it("gives each run's figure, a dissent's own and a run that didn't run", () => {
    const s7 = cellsOf(OK, OK.cells, "S7");
    expect(s7.map((c) => c.system)).toEqual(["erp", "ana"]);
    expect(runValues(OK, got(s7[1]))).toEqual(["$17,900.00", "$17,900.00", "$18,220.00"]);
    const refused = read({ state: "refused" });
    const ana = got(cellsOf(refused, refused.cells, "S1")[1]);
    expect(runValues(refused, ana)).toEqual(["$4,066.00", "$4,066.00", "didn't run"]);
  });

  it("links the labels LOGIQ asked about", () => {
    const asked = read({ state: "disagree" });
    expect(askedFor(asked, got(asked.scenarios[0]))).toEqual(["D1"]);
    expect(askedFor(OK, got(OK.scenarios[0]))).toEqual([]);
  });
});

describe("systems", () => {
  it("truncates the source directory-first and shades the cited lines", () => {
    expect(shortPath("a/b/c/d.py")).toBe("…/c/d.py");
    expect(shortPath("d.py")).toBe("d.py");
    expect(sourceLine(system("erp"))).toBe("…/pricing_rule/pricing_rule.py L412–L415 @ a41c9e2");
    expect(sourceLine(system("db"))).toBe("schema @ 15:20");
    expect(sourceLine(system("ana"))).toBe(
      "IQ Revenue Plan · REV01 · Net Price · formulas @ 14:33",
    );
    // A planning revision is Anaplan's lastModified: relative, never the raw ISO time.
    const plan = { ...system("ana"), commit: threeDaysAgo() };
    expect(sourceLine(plan)).toBe(
      "IQ Revenue Plan · REV01 · Net Price · formulas as of 3 days ago",
    );
    expect(citedLines(system("erp"), got(got(SYSTEMS[0]).sources?.[0]).ref)).toEqual([413, 414]);
  });

  it("needs a model or schema change where the proposed structure lands", () => {
    expect(needOf(system("ana"), OK.proposed)).toBe("model");
    expect(needOf(system("db"), OK.proposed)).toBe("schema");
    expect(needOf(system("erp"), OK.proposed)).toBeNull();
  });

  it("lists each run's code and the proposed rows with the runs' agreement", () => {
    expect(codeRuns(OK, "erp").map((r) => r.label)).toEqual([
      "Run 1 · sets the figures",
      "Run 2",
      "Run 3",
    ]);
    expect(codeRuns(OK, "db")).toEqual([]);
    const [db, ana] = OK.proposed.map((p) => proposedRows(OK, p));
    expect(db?.[0]).toMatchObject({
      name: "loyalty_tier.customer",
      agreement: { agreement: "agreed", label: "3/3 agree" },
    });
    expect(ana?.[0]).toMatchObject({
      agreement: { agreement: "disagree", label: "Runs disagree" },
    });
    expect(proposedRows(OK, { ...got(PROPOSED[0]), system: "gone" })[0]?.agreement).toBeUndefined();
  });
});

describe("Try your own's fields", () => {
  it("leaves out the proposed structure and labels the units", () => {
    const fields = got(okSimulation(ROWS).record_schema).fields;
    expect(formFields(fields).map((f) => f.name)).toEqual([
      "customer",
      "earlier_paid",
      "total_cents",
      "currency",
    ]);
    expect(fieldLabel(money)).toBe("Total (USD)");
    expect(fieldLabel({ ...money, unit: "XXX cents" })).toBe("Total (currency not stated)");
    expect(fieldLabel({ ...money, unit: "XXX cents" }, true)).toBe(
      "Total (in the record's currency)",
    );
    expect(fieldLabel({ name: "weight", type: "decimal", unit: "kg" })).toBe("Weight (kg)");
    expect(fieldLabel(field("int"))).toBe("Earlier paid");
    expect(currencyOf({ type: "decimal", unit: "USD cents" })).toBeNull();
  });

  it("shows cents as an amount, and parses an amount back to whole cents by its digits", () => {
    expect(inputOf(money, 1425000)).toBe("14250.00");
    expect(inputOf(money, 5)).toBe("0.05");
    expect(inputOf(money, -120)).toBe("-1.20");
    expect(inputOf(field("bool"), true)).toBe("true");
    expect(inputOf(field("int"), null)).toBe("");
    expect(parseInput(money, "14,250.5")).toEqual({ ok: true, value: 1425050 });
    expect(parseInput(money, "-1.2")).toEqual({ ok: true, value: -120 });
    expect(parseInput(money, "12.345")).toEqual({
      ok: false,
      error: "Total must be an amount, such as 1200.50.",
    });
  });

  it("checks each type and names the problem", () => {
    expect(parseInput(field("int"), "")).toEqual({ ok: false, error: "Enter earlier paid." });
    expect(parseInput(field("int"), "2")).toEqual({ ok: true, value: 2 });
    expect(parseInput(field("int"), "2.5").ok).toBe(false);
    expect(parseInput(field("int"), "9007199254740993")).toEqual({
      ok: false,
      error: "Earlier paid is too large.",
    });
    expect(parseInput(money, "90071992547409.93")).toEqual({
      ok: false,
      error: "Total is too large.",
    });
    expect(parseInput(field("decimal"), "12.50")).toEqual({ ok: true, value: "12.50" });
    expect(parseInput(field("decimal"), "x").ok).toBe(false);
    expect(parseInput(field("date"), "2027-01-01")).toEqual({ ok: true, value: "2027-01-01" });
    expect(parseInput(field("date"), "1 Jan").ok).toBe(false);
    expect(parseInput(field("bool"), "false")).toEqual({ ok: true, value: false });
    expect(parseInput(field("enum", { values: ["USD"] }), "USD")).toEqual({
      ok: true,
      value: "USD",
    });
    expect(parseInput(field("enum", { values: ["USD"] }), "EUR").ok).toBe(false);
    expect(parseInput(field("str"), " Northgate, Inc ")).toEqual({
      ok: true,
      value: "Northgate, Inc",
    });
    const { record, errors } = recordOf([money, field("int")], {
      total_cents: "10",
      earlier_paid: "",
    });
    expect(record).toEqual({ total_cents: 1000 });
    expect(errors).toEqual({ earlier_paid: "Enter earlier paid." });
  });
});

describe("Keep and Remove", () => {
  it("are allowed in business review and sign-off only, and confirm in sign-off", () => {
    expect(keepsIn("in_business_review")).toBe(true);
    expect(keepsIn("awaiting_approvals")).toBe(true);
    expect(keepsIn("approved_for_dev")).toBe(false);
    expect(inSignOff("awaiting_approvals")).toBe(true);
    expect(inSignOff("in_business_review")).toBe(false);
  });
});

describe("the structure's drafts", () => {
  it("lists each system's DDL and model change, and no code patch", () => {
    expect(structureDrafts(OK).map((d) => [d.word, d.label])).toEqual([
      ["DDL", "uat-db"],
      ["model change", "IQ Revenue Plan"],
    ]);
  });
});

describe("figures compared that round alike (CR-1063's review)", () => {
  const NEAR = "791.4933282548091068274123968";
  const OTHER = "791.4911111111111111111111111";
  const sim = {
    ...OK,
    outputs: OK.outputs.map((o) => ({ ...o, type: "decimal" as const, unit: "u" })),
  };
  const s1 = OK.cells
    .filter((c) => c.scenario === "S1")
    .map((c, i) => ({ ...c, to_be: { net_total_cents: i ? OTHER : NEAR, discount_cents: "1" } }));

  it("a row split by system reads each system's exact value", () => {
    const after = figures(sim, s1, "S1").after.filter((a) => a.label === "Net total");
    expect(after.map((a) => a.text)).toEqual([`${NEAR} u`, `${OTHER} u`]);
  });

  it("a tried record's words read each system's exact value", () => {
    expect(triedWords(sim, { n: "Y1", cells: s1 })).toContain(
      `Net total ${NEAR} u, Net total ${OTHER} u`,
    );
  });

  it("a row split by system that doesn't round alike stays rounded", () => {
    const apart = s1.map((c, i) => ({
      ...c,
      to_be: { ...c.to_be, net_total_cents: i ? "12.5" : NEAR },
    }));
    const after = figures(sim, apart, "S1").after.filter((a) => a.label === "Net total");
    expect(after.map((a) => a.text)).toEqual(["791.49 u", "12.5 u"]);
  });
});

describe("columns compared that round alike (CR-1063's second review)", () => {
  const sim = {
    ...OK,
    outputs: OK.outputs.map((o) => ({ ...o, type: "decimal" as const, unit: "u" })),
  };
  const s1 = OK.cells
    .filter((c) => c.scenario === "S1")
    .map((c) => ({
      ...c,
      as_is: { net_total_cents: "0.018257", discount_cents: "1" },
      to_be: { net_total_cents: "0.018301", discount_cents: "1" },
    }));

  it("Today and After that round alike read exact, and the row isn't unchanged", () => {
    const f = figures(sim, s1, "S1");
    const net = (shown: typeof f.today) => shown.find((x) => x.label === "Net total")?.text;
    expect(net(f.today)).toBe("0.018257 u");
    expect(net(f.after)).toBe("0.018301 u");
    expect(f.unchanged).toBe(false);
    // An output that didn't move stays as it was.
    expect(f.after.find((x) => x.label === "Discount")?.text).toBe("1 u");
  });

  it("Signed and After that round alike read exact", () => {
    const after = figures(sim, s1, "S1").after;
    const signed = signedFigures(sim, { net_total_cents: "0.018299", discount_cents: "1" });
    const [was = [], now = []] = apartColumns(signed, after);
    expect(was.find((x) => x.label === "Net total")?.text).toBe("0.018299 u");
    expect(now.find((x) => x.label === "Net total")?.text).toBe("0.018301 u");
  });

  it("an output code already rounded by a declared rule shows as written, never rounded again", () => {
    const ruled = {
      ...sim,
      outputs: sim.outputs.map((o, i) =>
        i ? o : { ...o, unit: null, rounding: { places: "rate_places", mode: "rate_mode" } },
      ),
    };
    const cells = s1.map((c) => ({ ...c, to_be: { ...c.to_be, net_total_cents: "0.08254" } }));
    expect(figures(ruled, cells, "S1").after.find((x) => x.label === "Net total")).toEqual({
      system: null,
      label: "Net total",
      text: "0.08254",
      wraps: false,
    });
  });
});

describe("afterLabel and afterWords", () => {
  it("say what the after is: a change, or a what-if that proposes none (CR-1065)", () => {
    const change = { no_change: null } as unknown as CrSimulation;
    const whatIf = { no_change: { decision: "D1" } } as unknown as CrSimulation;
    expect([afterLabel(change), afterWords(change)]).toEqual(["After", "after the change"]);
    expect([afterLabel(whatIf), afterWords(whatIf)]).toEqual([
      "With the what-if",
      "with the what-if",
    ]);
  });
});
