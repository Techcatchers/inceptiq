import { describe, expect, it } from "vitest";
import { KB_D142, KB_D184, KB_DECISION } from "@/test/kb-fixtures";
import {
  byLine,
  decisionStateFrom,
  decisionStatusWord,
  replacements,
  retirable,
  rulesText,
  scalarText,
  stateItems,
} from "./decisions";

describe("decisions", () => {
  it("reads the toggle's state from the URL, In force by default", () => {
    expect(decisionStateFrom("retired")).toBe("retired");
    expect(decisionStateFrom(null)).toBe("in_force");
    expect(decisionStateFrom("nope")).toBe("in_force");
  });

  it("puts each count beside its state once it's known", () => {
    expect(stateItems({ in_force: 43, retired: 0 }).map((i) => i.label)).toEqual([
      "In force 43",
      "Superseded",
      "Retired 0",
    ]);
  });

  it("words a status, and retires only confirmed ones", () => {
    expect(decisionStatusWord("disputed")).toBe("In force");
    expect(decisionStatusWord("stated")).toBe("Stated");
    expect(decisionStatusWord("retired")).toBe("Retired");
    expect(retirable("confirmed")).toBe(true);
    expect(retirable("stated")).toBe(false);
    expect(retirable("disputed")).toBe(false);
    expect(retirable("superseded")).toBe(false);
  });

  it("says who decided, for which department", () => {
    expect(byLine(KB_D142)).toBe("Priya Raman for Finance");
    expect(byLine({ by: null, department: KB_D142.department })).toBe("Finance");
    expect(byLine({ by: null, department: null })).toBeNull();
  });

  it("writes engine rules one a line", () => {
    expect(rulesText({ credits_reduce_basis: true, credit_scope: "customer" })).toBe(
      'credits_reduce_basis = true\ncredit_scope = "customer"',
    );
    expect(rulesText(null)).toBeNull();
    expect(rulesText({})).toBeNull();
    expect(rulesText([1])).toBe("[1]");
    expect(scalarText("b77d0e1")).toBe("b77d0e1");
    expect(scalarText(3)).toBe("3");
  });

  it("offers only later confirmed decisions on the key as replacements", () => {
    expect(replacements(KB_DECISION).map((d) => d.id)).toEqual(["D-0184"]);
    const later = { ...KB_D184, status: "superseded" };
    expect(replacements({ ...KB_DECISION, on_key: [later, KB_D142] })).toEqual([]);
    const expired = { ...KB_D184, valid_until: "2026-01-01T00:00:00Z" };
    expect(replacements({ ...KB_DECISION, on_key: [expired, KB_D142] })).toEqual([]);
  });
});
