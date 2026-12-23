import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import { KB_NODE } from "@/test/kb-fixtures";
import {
  browseFrom,
  browseHref,
  browseStatus,
  countsLine,
  findingText,
  isStatus,
  isTime,
  kbHref,
  kindCount,
  kindFrom,
  kindOne,
  kindPlural,
  lines,
  linkLabel,
  linkSentence,
  plural,
  possessive,
  resourceIcon,
  roleWords,
  rowMeta,
  searchable,
  shortRef,
  shortVersion,
  viewFrom,
  whereShort,
} from "./helpers";

const params = (q: string) => new URLSearchParams(q);

describe("the URL", () => {
  it("reads one view: an entry, a decision, a contract version, a source, else the tab", () => {
    expect(viewFrom(params("node=13835"))).toEqual({ kind: "entry", id: 13835 });
    expect(viewFrom(params("decision=D-0142"))).toEqual({ kind: "decision", id: "D-0142" });
    expect(viewFrom(params("contract=CR-1042:2"))).toEqual({
      kind: "contract",
      cr: "CR-1042",
      version: 2,
    });
    expect(viewFrom(params("source=con_github"))).toEqual({ kind: "source", id: "con_github" });
    expect(viewFrom(params("tab=decisions"))).toEqual({ kind: "tab", tab: "decisions" });
  });

  it("falls back to Sources for a bad tab, node or contract version", () => {
    expect(viewFrom(params("tab=nope"))).toEqual({ kind: "tab", tab: "sources" });
    expect(viewFrom(params("node=-3"))).toEqual({ kind: "tab", tab: "sources" });
    expect(viewFrom(params("contract=CR-1042"))).toEqual({ kind: "tab", tab: "sources" });
  });

  it("writes hrefs, leaving out empty values", () => {
    expect(kbHref()).toBe("/knowledge/");
    expect(kbHref({ tab: "browse", q: "", kind: null })).toBe("/knowledge/?tab=browse");
    expect(
      browseHref({ q: " flt ", kind: "symbol", linked: { id: 3, edge: "calls", direction: "in" } }),
    ).toBe("/knowledge/?tab=browse&q=flt&kind=symbol&linked=3&edge=calls&dir=in");
  });

  it("reads Browse's filters, refusing an unknown kind or edge", () => {
    expect(browseFrom(params("q=commission&kind=symbol&src=con_github"))).toEqual({
      q: "commission",
      kind: "symbol",
      connectionId: "con_github",
      linked: null,
    });
    expect(browseFrom(params("kind=widget&linked=3&edge=bogus")).kind).toBeNull();
    expect(browseFrom(params("linked=3&edge=bogus")).linked).toBeNull();
    expect(browseFrom(params("linked=3&edge=reads&dir=out")).linked).toEqual({
      id: 3,
      edge: "reads",
      direction: "out",
    });
  });

  it("searches from 2 characters", () => {
    expect(searchable("a")).toBe(false);
    expect(searchable(" ab ")).toBe(true);
    expect(searchable(null)).toBe(false);
  });
});

describe("words", () => {
  it("names kinds: the plural for the table, the singular for a row, the symbol's own kind", () => {
    expect(kindPlural("symbol")).toBe("Functions and symbols");
    expect(kindFrom("table")).toBe("Database");
    expect(kindOne(KB_NODE)).toBe("Method");
    expect(kindOne({ kind: "symbol", symbol_kind: null })).toBe("Symbol");
    expect(kindOne({ kind: "line_item", symbol_kind: null })).toBe("Line item");
    expect(kindCount("model", 1)).toBe("1 planning model");
    expect(kindCount("module", 41)).toBe("41 modules");
  });

  it("gives each resource kind its icon", () => {
    expect(resourceIcon("repo")).not.toBe(resourceIcon("model"));
    expect(resourceIcon("table")).not.toBe(resourceIcon("tickets"));
  });

  it("says where an entry lives", () => {
    expect(lines(259, 291)).toBe("L259–L291");
    expect(lines(3, 3)).toBe("L3");
    expect(lines(null, null)).toBeNull();
    expect(whereShort(KB_NODE)).toBe("selling_controller.py L259");
    expect(whereShort({ ...KB_NODE, path: null })).toBe("kestrel-co/erpnext");
    expect(rowMeta({ ...KB_NODE, is_test: true })).toBe(
      "Method · test file · erpnext/controllers/selling_controller.py L259–L291",
    );
    expect(rowMeta({ ...KB_NODE, path: null, kind: "model", symbol_kind: null })).toBe(
      "Planning model · kestrel-co/erpnext",
    );
  });

  it("reads links from the neighbour's side, and says name-only matches", () => {
    expect(linkLabel("calls", "in")).toBe("Called by");
    expect(linkLabel("contains", "out")).toBe("Contains");
    expect(linkSentence({ kind: "calls", direction: "in", heuristic: false }, "flt")).toBe(
      "calls flt",
    );
    expect(linkSentence({ kind: "reads", direction: "out", heuristic: true }, "Pay")).toBe(
      "read by Pay, matched by name only",
    );
  });

  it("words findings from the API's counts", () => {
    expect(findingText({ kind: "name_only", direction: "out", count: 4, of: 4 })).toBe(
      "All 4 of its calls were matched by name only.",
    );
    expect(findingText({ kind: "cross_language", direction: "in", count: 3, of: 3412 })).toBe(
      "3 of its 3,412 callers go to another language.",
    );
    expect(findingText({ kind: "name_only", direction: "in", count: 1, of: 1 })).toBe(
      "Its only caller was matched by name only.",
    );
    expect(findingText({ kind: "cross_language", direction: "out", count: 1, of: 9 })).toBe(
      "1 of its 9 calls goes to another language.",
    );
  });

  it("formats versions, counts and names", () => {
    expect(shortVersion("0993447a1b2c3d4e5f60718293a4b5c6d7e8f901")).toBe("0993447");
    expect(shortVersion("2026-11-14T09:39:00+0000")).toBe("2026-11-14T09:39:00+0000");
    expect(isTime("2026-11-14T09:39:00+0000")).toBe(true);
    expect(isTime("0993447")).toBe(false);
    expect(shortRef("kestrel-co/erpnext")).toBe("erpnext");
    expect(countsLine({ reads: 5, calls: 1000, imports: 0 }, (k) => k)).toBe(
      "1,000 calls · 5 reads",
    );
    expect(plural(1, "entry", "entries")).toBe("1 entry");
    expect(plural(2, "decision")).toBe("2 decisions");
    expect(roleWords("change_target")).toBe("Change target");
    expect(possessive("Kestrel Components")).toBe("Kestrel Components'");
    expect(possessive("Comp plan FY27")).toBe("Comp plan FY27's");
  });

  it("says Browse's status line", () => {
    const filter = { q: "commission" };
    expect(browseStatus({ filter, total: 214, shown: 50, searching: false })).toBe(
      "214 matches for “commission” · showing 50",
    );
    expect(browseStatus({ filter: { q: "c" }, total: 1, shown: 1, searching: false })).toBe(
      "1 entry",
    );
    expect(browseStatus({ filter, total: 1, shown: 1, searching: false })).toBe(
      "1 match for “commission”",
    );
    expect(browseStatus({ filter, total: 0, shown: 0, searching: true })).toBe("Searching…");
  });

  it("knows a failed query's status", () => {
    expect(isStatus(new ApiError(403, "no"), 403)).toBe(true);
    expect(isStatus(new Error("no"), 403)).toBe(false);
  });
});
