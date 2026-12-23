import { describe, expect, it } from "vitest";
import { contract as build, contractWorld } from "@/test/contract-api";
import {
  countsOf,
  fixHeadline,
  fixList,
  differing,
  matrixCell,
  matrixColumns,
  matrixRows,
  readingLines,
  rederivedLines,
  statusLine,
  tabFigure,
  totalsLine,
  traceText,
} from "./conformance";
import { commitTitle, shortCommit, sourceLabel, sourceTitle } from "./helpers";
import { threeDaysAgo } from "@/test/simulate-predraft";
import { Contract, type ConformanceCell } from "./schemas";

const contractOf = (
  state: "signing" | "signed" | "fixed",
  over: Parameters<typeof contractWorld>[0] = {},
) => Contract.parse(build(contractWorld({ state, user: "kenji.watanabe", ...over })));

describe("conformance", () => {
  it("counts each system's cells and says its status", () => {
    const c = contractOf("signed");
    const [erp, db, ana] = c.systems;
    expect(countsOf(c.conformance?.cells ?? [])).toEqual({
      pass: 8,
      fail: 6,
      waits: 6,
      notRun: 0,
      total: 20,
    });
    expect(erp && statusLine(c, erp)).toBe("4 of 10 pass · 6 fail");
    expect(db && statusLine(c, db)).toBe("No matrix column of its own");
    expect(ana && statusLine(c, ana)).toBe("4 of 10 pass · 6 need the model change first");
    expect(erp && statusLine(contractOf("signing"), erp)).toBe(
      "Not run yet: runs once every signature is in",
    );
  });

  it("totals the matrix, or says it hasn't run", () => {
    expect(totalsLine(contractOf("signed"))).toBe("8 of 20 pass · 6 not checked");
    expect(totalsLine(contractOf("signing"))).toBeNull();
    expect(tabFigure(contractOf("signed"))).toBe("8/20");
    expect(tabFigure(contractOf("signing"))).toBe("–");
  });

  it("lists what's left to fix, by system and decision", () => {
    const fixes = fixList(contractOf("signed"));
    expect(fixes.map((f) => [f.system.id, f.fail, f.fails, f.waits])).toEqual([
      ["erp", 6, "D1 on S1, S3, S4 · cap on S5, S6, S7", null],
      ["ana", 0, "", "6 not checked: they need the model change first (Loyalty Eligible?)"],
    ]);
    expect(fixHeadline(contractOf("signed"))).toBe("6 checks to fix · 6 wait for the model change");
    expect(fixHeadline(contractOf("fixed"))).toBe("6 wait for the model change");
  });

  it("headlines a clean run, a not-run one and mixed waits", () => {
    const c = contractOf("fixed");
    const cells = c.conformance?.cells ?? [];
    const pass = cells.map((x) => ({ ...x, status: "pass" as const }));
    expect(fixHeadline({ ...c, conformance: { cells: pass, rederiving: [] } })).toBe(
      "Every check passes",
    );
    const notRun = cells.map((x) => ({ ...x, status: "not_run" as const }));
    expect(fixHeadline({ ...c, conformance: { cells: notRun, rederiving: [] } })).toBe(
      "20 not checked",
    );
    const mixed = cells.map((x) => ({ ...x, status: "waits_structure" as const }));
    expect(fixHeadline({ ...c, conformance: { cells: mixed, rederiving: [] } })).toBe(
      "20 wait for new structure",
    );
    const one = [{ ...(cells[0] as ConformanceCell), status: "fail" as const, breaks: [] }];
    expect(fixHeadline({ ...c, conformance: { cells: one, rederiving: [] } })).toBe(
      "1 check to fix",
    );
    expect(fixList({ ...c, conformance: { cells: one, rederiving: [] } })[0]?.fails).toBe(
      "? on S1",
    );
  });

  it("labels each matrix cell in words", () => {
    const cell = contractOf("signed").conformance?.cells[0] as ConformanceCell;
    // the outputs that differ, not every decision the scenario exercises (CR-1055)
    expect(matrixCell(cell, "code")).toEqual({
      status: "fail",
      label: "Fail · Net total, Discount",
    });
    const level = { ...cell, as_is: cell.to_be }; // no output differs: its decisions
    expect(matrixCell(level, "code").label).toBe("Fail · D1");
    expect(matrixCell({ ...level, breaks: [] }, "code").label).toBe("Fail");
    const expected = cell.to_be ?? {};
    const asText = { ...expected, net_total_cents: `${String(expected.net_total_cents)}.0` };
    expect(differing({ ...cell, as_is: asText })).toEqual([]); // the same figure, written longer
    expect(matrixCell({ ...cell, status: "pass" }, "code").label).toBe("Pass");
    expect(matrixCell({ ...cell, status: "waits_structure" }, "database").label).toBe(
      "Not checked · needs the schema change first",
    );
    expect(matrixCell({ ...cell, status: "waits_structure" }, "code").label).toBe(
      "Not checked · needs the change first",
    );
    expect(matrixCell({ ...cell, status: "not_run" }, "code")).toEqual({
      status: "not_run",
      label: "Not checked",
    });
    expect(matrixCell({ ...cell, status: "not_run", reason: "refs_gone" }, "code").label).toBe(
      "Not checked · what it cites is gone",
    );
  });

  it("builds the matrix's columns and rows, left-out scenarios last", () => {
    const c = contractOf("signed");
    expect(matrixColumns(c).map((x) => x.sub)).toEqual([
      "change target · code @ a41c9e2",
      "change target · formulas @ 15:20",
    ]);
    const consumer = {
      ...c,
      systems: c.systems.map((s) => ({ ...s, roles: ["consumer" as const] })),
    };
    expect(matrixColumns(consumer)[0]?.sub).toBe("consumer · expected to match · code @ a41c9e2");
    const rows = matrixRows(c, undefined, (id) => `left out ${id}`);
    expect(rows[0]).toMatchObject({ id: "S1", title: "S1", sub: "expected 406,600" });
    expect(rows.at(-1)).toMatchObject({ id: "S11", leftOut: "left out S11", cells: {} });
  });

  it("reads a trace as one line", () => {
    expect(traceText(undefined)).toBeNull();
    expect(
      traceText([
        { label: "earlier", value: 3 },
        { label: "disc", value: "214.00" },
      ]),
    ).toBe("earlier 3 → disc 214.00");
    expect(traceText({ steps: 2 })).toBe('{"steps":2}');
  });

  it("says what act 6 is reading, then what it re-derived, at a short commit", () => {
    const queued = contractOf("signed", { pending: 1 });
    expect(readingLines(queued)).toEqual(["Reading ERPNext at b72e0d1…"]);
    const plan = {
      ...queued,
      conformance: { cells: [], rederiving: [{ system: "ana", commit: "16:05" }] },
    };
    expect(readingLines(plan)).toEqual(["Reading IQ Revenue Plan at 16:05…"]);
    const anaplan = {
      ...queued,
      conformance: { cells: [], rederiving: [{ system: "ana", commit: threeDaysAgo() }] },
    };
    expect(readingLines(anaplan)).toEqual(["Reading IQ Revenue Plan as of 3 days ago…"]);
    const done = contractOf("fixed");
    expect(rederivedLines(queued, done)).toEqual([
      { reread: true, line: "ERPNext re-derived at b72e0d1" },
    ]);
    // The job stored nothing (a failed sync): no new re-derivation for that system.
    expect(rederivedLines(queued, contractOf("signed"))).toEqual([
      { reread: false, line: "ERPNext wasn't re-read: run checks again to retry" },
    ]);
    // A revert back to a commit read before (A, B, then A again) is still a new re-derivation.
    const entry = (commit: string, hm: string) => ({
      system: "erp",
      commit,
      at: `2026-11-15T${hm}:00Z`,
    });
    const history = [entry("aaaaaaa1", "15:30"), entry("bbbbbbb2", "15:40")];
    const before = {
      ...queued,
      conformance: {
        cells: [],
        rederived: history,
        rederiving: [{ system: "erp", commit: "aaaaaaa1" }],
      },
    };
    const after = {
      ...done,
      conformance: {
        cells: [],
        rederived: [...history, entry("aaaaaaa1", "15:50")],
        rederiving: [],
      },
    };
    expect(rederivedLines(before, after)).toEqual([
      { reread: true, line: "ERPNext re-derived at aaaaaaa" },
    ]);
    expect(matrixColumns(done)[0]?.sub).toBe("change target · code @ b72e0d1");
    expect(sourceLabel("formulas@15:20")).toBe("formulas @ 15:20");
    expect(sourceLabel("seeded")).toBe("seeded");
  });

  it("shows a planning revision's time relative, with the exact moment for the hover", () => {
    const now = new Date("2026-11-17T12:00:00Z");
    const rev = "2026-11-14T10:23:00.000+0000";
    expect(shortCommit(rev, now)).toBe("3 days ago");
    expect(shortCommit("b72e0d1c9a", now)).toBe("b72e0d1");
    expect(sourceLabel(`formulas@${threeDaysAgo()}`)).toBe("formulas as of 3 days ago");
    expect(sourceTitle(`formulas@${rev}`)).toMatch(/^14 Nov 2026, \d\d:23$/);
    expect(sourceTitle("code@b72e0d1")).toBeUndefined();
    expect(commitTitle("15:20")).toBeUndefined();
  });

  it("names a differing proposed object as what a fail breaks", () => {
    const c = contractOf("fixed", { lands: "differs_bare" });
    const cell = c.conformance?.cells.find((x) => x.system === "ana" && x.status === "fail");
    expect(cell && matrixCell(cell, "planning").label).toBe("Fail · structure differs");
    expect(fixList(c).find((f) => f.system.id === "ana")?.fails).toBe(
      "structure differs on S1, S3, S4, S5, S6, S7",
    );
  });
});

describe("the conformance proof's expected figure (CR-1063's review)", () => {
  it("is exact, never rounded: the business signs against it", () => {
    const c = contractOf("signed");
    const near = "791.4933282548091068274123968";
    const first = c.outcomes[0];
    if (!first) throw new Error("no outcome");
    const name = Object.keys(first.outputs)[0] ?? "";
    const long = {
      ...c,
      outputs: [{ name, unit: "units" }],
      outcomes: [{ ...first, outputs: { ...first.outputs, [name]: near } }],
    };
    expect(matrixRows(long, undefined, () => "")[0]?.sub).toBe(`expected ${near} units`);
  });
});
