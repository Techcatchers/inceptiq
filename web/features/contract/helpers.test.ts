import { describe, expect, it } from "vitest";
import { contract as build, contractWorld, simulation } from "@/test/contract-api";
import { PEOPLE } from "@/test/fixtures";
import {
  isDataTab,
  agreementLabel,
  contractHref,
  mixLine,
  outputLabel,
  outputNames,
  protolabLine,
  provenanceOf,
  reasonWords,
  resetNote,
  runWords,
  scenarioAgreement,
  scenarioTitle,
  signersOf,
  signsFor,
  tabFrom,
  tabItems,
  tally,
  touchedWords,
  touchSummary,
  kindLabel,
  schemaRows,
  withParams,
} from "./helpers";
import { Contract, CrSimulation } from "./schemas";

const contractOf = (over: Parameters<typeof contractWorld>[0] = {}) =>
  Contract.parse(build(contractWorld(over)));
const simOf = (over: Parameters<typeof contractWorld>[0] = {}) =>
  CrSimulation.parse(simulation(contractWorld(over)));

describe("the URL", () => {
  it("applies a patch to the query string, a null removing its key", () => {
    const params = new URLSearchParams("cr=CR-1&tab=overview&cell=S1.erp");
    expect(withParams(params, { cell: null, trace: "s5" })).toBe("cr=CR-1&tab=overview&trace=s5");
  });

  it("reads a known tab, else Overview, and builds links with extra state", () => {
    expect(tabFrom("drafts")).toBe("drafts");
    expect(tabFrom("monitors")).toBe("overview");
    expect(tabFrom(null)).toBe("overview");
    expect(contractHref("CR-1061", "conformance", { cell: "S5.ana" })).toBe(
      "/requests/contract/?cr=CR-1061&tab=conformance&cell=S5.ana",
    );
    expect(contractHref("CR 1")).toBe("/requests/contract/?cr=CR+1&tab=overview");
  });
});

describe("signers and people", () => {
  it("names each department's signer and time, who it waits on, and a mentioned person", () => {
    const signers = signersOf(contractOf({ tagged: "lena.brandt", lapsed: true }), PEOPLE);
    expect(signers.map((s) => [s.label, s.kind, s.state, s.name, s.at])).toEqual([
      ["Sales Operations", "department", "signed", "Aisha Karim", "14:52"],
      ["Engineering", "department", "signed", "Kenji Watanabe", "15:03"],
      ["Finance", "department", "waiting", undefined, undefined],
      ["Lena Brandt", "person", "waiting", undefined, undefined],
      ["Joel Mensah", "person", "lapsed", undefined, undefined],
    ]);
    expect(signersOf(contractOf(), [])[0]?.name).toBeUndefined();
  });

  it("counts one press for Finance and for the mentioned person", () => {
    const c = contractOf({ state: "signed", tagged: "tomas.ferreira" });
    expect(signersOf(c, PEOPLE).map((s) => [s.label, s.state, s.name])).toEqual([
      ["Sales Operations", "signed", "Aisha Karim"],
      ["Engineering", "signed", "Kenji Watanabe"],
      ["Finance", "signed", "Tomás Ferreira"],
      ["Tomás Ferreira", "signed", "Tomás Ferreira"],
    ]);
  });

  it("marks a department signed by an assignee, and a person's own signature plainly", () => {
    const c = contractOf({ state: "signed", multi: true, tagged: "lena.brandt" });
    expect(signersOf(c, PEOPLE).map((s) => [s.label, s.state, s.assigned ?? false])).toEqual([
      ["Sales Operations", "signed", false],
      ["Engineering", "signed", false],
      ["Finance", "signed", false],
      ["Compensation", "signed", true],
      ["Lena Brandt", "signed", false],
    ]);
  });

  it("says what a signature counts for", () => {
    const finance = { name: "Finance" };
    expect(signsFor([finance], false)).toBe("for Finance");
    expect(signsFor([finance, { name: "Compensation" }], false)).toBe(
      "for Finance and Compensation",
    );
    expect(signsFor([finance], true)).toBe("for Finance and as yourself");
    expect(signsFor([], true)).toBe("as yourself");
  });

  it("notes a reset on a later version until someone signs it again", () => {
    expect(resetNote(contractOf({ state: "v2" }))).toBe("Reset at 14:59, when S12 was added");
    expect(resetNote(contractOf())).toBeUndefined();
  });

  it("says what made a version", () => {
    const v = contractOf().history[0];
    expect(reasonWords(undefined)).toBe("");
    expect(reasonWords(v)).toBe("D1, D2, D3 changed");
    expect(reasonWords(v && { ...v, changed: [] })).toBe("v1 was built");
    const reason = { added: [], removed: ["S3", "S4"], decisions: [], by: null };
    expect(reasonWords(v && { ...v, reason })).toBe("S3, S4 were removed");
    expect(reasonWords(v && { ...v, reason: { ...reason, removed: [], decisions: ["D2"] } })).toBe(
      "D2 changed",
    );
  });
});

describe("the run agreement", () => {
  it("marks each scenario by its worst cell, and counts them", () => {
    const sim = simOf();
    const marks = scenarioAgreement(sim);
    expect(marks.get("S7")).toEqual({ agreement: "majority", votes: 2, ran: 3 });
    expect(agreementLabel(marks.get("S11") ?? { agreement: "agreed", votes: 3, ran: 3 }, 3)).toBe(
      "Runs disagree",
    );
    expect(agreementLabel({ agreement: "partial", votes: 2, ran: 2 }, 3)).toBe(
      "2 of 3 ran · agree",
    );
    expect(tally(sim)).toEqual({
      agreed: ["S1", "S2", "S3", "S4", "S5", "S6", "S8", "S9", "S10"],
      majority: ["S7"],
      disagree: ["S11"],
    });
    const partial = { ...sim, cells: [{ ...sim.cells[0], ran: 2 } as (typeof sim.cells)[0]] };
    expect(scenarioAgreement(partial).get("S1")?.agreement).toBe("partial");
  });

  it("writes the PROTOLAB line, shorter without the pinned simulation", () => {
    const c = contractOf();
    expect(protolabLine(c, simOf())).toBe(
      "SIM-0007 · the runs' majority; run 1 breaks ties · code c91f3a0 · 9 of 11 scenarios agree 3/3, 1 left out",
    );
    expect(protolabLine(c, undefined)).toBe("SIM-0007 · code c91f3a0");
    expect(protolabLine({ ...c, excluded: [] }, simOf())).toMatch(/agree 3\/3$/);
  });

  it("names each run, and why one didn't finish", () => {
    const run = { model: "Claude", ok: true, code_hash: "x", failures: [] };
    expect(runWords(run, 0, 0)).toBe("Claude · breaks ties · every check passed");
    expect(runWords(run, 1, 0)).toBe("Claude");
    expect(runWords({ ...run, ok: false, failures: ["schema_invalid"] }, 2, 0)).toBe(
      "Claude · didn't finish: schema invalid",
    );
    expect(runWords({ ...run, ok: false }, 2, 0)).toBe("Claude · didn't finish");
  });

  it("says where records came from", () => {
    const systems = [{ id: "db", label: "uat-db" }];
    expect(provenanceOf({ provenance: "connection:db" }, systems)).toEqual({
      kind: "connection",
      from: "uat-db",
    });
    expect(provenanceOf({ provenance: "planning:zz" }, systems)).toEqual({
      kind: "planning",
      from: "zz",
    });
    expect(
      provenanceOf({ provenance: "kept:per_sofia", added_by: "Sofia Lindqvist" }, systems),
    ).toEqual({
      kind: "kept",
      from: "Sofia Lindqvist",
    });
    expect(provenanceOf({ provenance: "generated" }, systems)).toEqual({
      kind: "generated",
      from: "",
    });
    expect(mixLine(simOf())).toBe("6 from IQ Revenue Plan, 3 from uat-db and 2 generated");
    expect(mixLine({ ...simOf(), scenarios: [] })).toBe("");
    expect(mixLine(simOf({ state: "v2" }))).toMatch(/and 1 kept$/);
  });
});

describe("outputs and scenarios", () => {
  it("titles a scenario from the simulation, else its ID", () => {
    expect(scenarioTitle("S5", simOf())).toBe("S5 · Discount lands exactly on the cap");
    expect(scenarioTitle("S5", undefined)).toBe("S5");
  });

  it("orders the outputs as the simulation does, and labels them", () => {
    const c = contractOf();
    expect(outputNames(c, simOf())).toEqual(["net_total_cents", "discount_cents"]);
    expect(outputNames(c, undefined)).toEqual(["net_total_cents", "discount_cents"]);
    expect(outputLabel("net_total")).toBe("Net total");
    expect(outputLabel("commission_cents")).toBe("Commission");
  });
});

describe("systems touched", () => {
  it("sums up what the change touches from the API's lists", () => {
    expect(touchSummary(contractOf())).toBe(
      "Touches 3 systems · changes 2 · not touched: HubSpot, Microsoft 365",
    );
    expect(touchSummary(contractOf({ bare: true }))).toBe("Touches 3 systems · changes 2");
    const one = contractOf();
    const only = one.systems[0];
    expect(touchSummary({ ...one, systems: only ? [only] : [], untouched: [] })).toBe(
      "Touches 1 system · changes 1",
    );
    const all = one.systems.map((s) => ({ ...s, roles: ["change_target" as const] }));
    expect(touchSummary({ ...one, systems: all, untouched: [] })).toBe(
      "Touches 3 systems · changes all 3",
    );
  });

  it("phrases what's touched from the counts by kind, never invented", () => {
    expect(touchedWords([])).toBeNull();
    expect(
      touchedWords([
        { ref: "f", kind: "function" },
        { ref: "a", kind: "column" },
        { ref: "b", kind: "column" },
        { ref: "Net Price", kind: "line_item" },
        { ref: "loyalty_tier", kind: "proposed" },
      ]),
    ).toBe("1 function changes · 2 columns read · 1 line item · new loyalty_tier");
  });
});

describe("the tab bar", () => {
  it("counts what needs the person on Overview, and a quiet figure on the rest", () => {
    const items = tabItems(contractOf(), "–");
    expect(items[0]).toMatchObject({ id: "overview", count: 1, countLabel: "1 needs you" });
    expect(items.map((t) => t.meta)).toEqual([undefined, "3", "10 + 1 left out", "–", "4", "1"]);
    expect(items[3]?.metaLabel).toBe("not run");
    const bare = tabItems(
      { ...contractOf({ bare: true, user: "ola.nwosu" }), excluded: [] },
      "8/20",
    );
    expect(bare.map((t) => t.meta)).toEqual([undefined, "3", "10", "8/20", "0", "1"]);
  });
});

describe("drafts", () => {
  it("labels draft kinds generically", () => {
    expect(
      ["code", "planning_formula", "planning_model", "db_schema"].map((k) =>
        kindLabel(k as "code"),
      ),
    ).toEqual(["Code patch", "Formula change", "Model change", "Schema change"]);
  });

  it("turns typed proposed objects into the schema table's rows", () => {
    const [db, plan] = contractOf().proposed;
    expect(schemaRows(db?.objects ?? [], "uat-db")[0]).toEqual({
      name: "loyalty_tier.customer",
      kind: "New column",
      shape: "text, not null, → tabCustomer.name",
      where: "uat-db",
    });
    expect(schemaRows(db?.objects ?? [], "uat-db")[1]?.shape).toBe("text, not null");
    expect(schemaRows(plan?.objects ?? [], "IQ Revenue Plan")[0]).toEqual({
      name: "REV01.Loyalty Eligible?",
      kind: "New line item",
      shape: "Boolean, by Customer",
      where: "IQ Revenue Plan · REV01",
    });
    expect(
      schemaRows(
        [
          { module: "M", name: "X", format: "Number" },
          { table: "t", name: "c", type: "date", nullable: true },
        ],
        "S",
      ),
    ).toEqual([
      { name: "M.X", kind: "New line item", shape: "Number", where: "S · M" },
      { name: "t.c", kind: "New column", shape: "date, nullable", where: "S" },
    ]);
  });
});

describe("the contract's tab widths", () => {
  it("gives the flow, scenarios, matrix and drafts the frame, and Decisions and History the measure", () => {
    for (const t of ["overview", "scenarios", "conformance", "drafts"] as const)
      expect(isDataTab(t)).toBe(true);
    expect(isDataTab("decisions")).toBe(false);
    expect(isDataTab("history")).toBe(false);
  });
});
