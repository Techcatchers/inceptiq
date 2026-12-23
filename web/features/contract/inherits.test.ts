import { describe, expect, it } from "vitest";
import { contract, contractWorld } from "@/test/contract-api";
import { changedOf, headerNotes, heldBy, inheritsLine, signWhy, signersLine } from "./inherits";
import { Contract } from "./schemas";

const read = (over: Parameters<typeof contractWorld>[0]) =>
  Contract.parse(contract(contractWorld(over)));

describe("what a contract inherits", () => {
  it("orders the changed scenarios with the not explained first", () => {
    const [entry] = read({ memory: "follows" }).inherits;
    expect(entry && changedOf(entry).map((s) => s.id)).toEqual(["I-04", "I-03"]);
  });

  it("words the card's line once the contract closed", () => {
    const [entry] = read({ memory: "follows" }).inherits;
    if (!entry) throw new Error("no entry");
    expect(inheritsLine(entry, true)).toMatch(
      /: it replaced ERPNext in CR-1042's contract, and conformance checks ERPNext against this one only\.$/,
    );
  });

  it("finds a department's parent from its reason, and none for the CR's own", () => {
    const c = read({ memory: "follows" });
    expect(signWhy(c, "dep_finance")).toEqual({
      name: "CR-1042's contract v2",
      anchor: "inherits-CR-1042-v2-erp",
      changed: 2,
      systems: "ERPNext",
      unexplained: ["I-04"],
    });
    expect(signWhy(c, "dep_engineering")).toBeNull();
  });

  it("says nothing in the header for a parent whose signers sign", () => {
    expect(headerNotes(read({ memory: "follows" }))).toEqual([]);
    expect(headerNotes(read({}))).toEqual([]);
  });

  it("names its signers generically when no signer's reason names the parent", () => {
    const c = read({ memory: "follows" });
    const [entry] = c.inherits;
    if (!entry) throw new Error("no entry");
    expect(signersLine({ ...c, signers: [] }, entry)).toBe(
      "What CR-1042's contract v2 signed changes, so its signers sign this contract too.",
    );
  });

  it("reads who the hold waits on, or null with no hold", () => {
    expect(heldBy(read({ memory: "held" }))).toBe("Sofia Lindqvist");
    expect(heldBy(read({}))).toBeNull();
  });
});
