import { describe, expect, it } from "vitest";
import { lineDiff, parsePatch, tokens, wordDiff } from "./text-diff";

describe("the word diff", () => {
  it("keeps quoted names whole and splits on symbols", () => {
    expect(tokens("Accounts Payable + 'Short-Term Loans'")).toEqual([
      "Accounts",
      " ",
      "Payable",
      " ",
      "+",
      " ",
      "'Short-Term Loans'",
    ]);
  });

  it("marks what a formula drops and adds, merging neighbours", () => {
    expect(wordDiff("Gross Price - Volume Discount", "Gross Price - Loyalty Discount")).toEqual([
      { op: "same", text: "Gross Price - " },
      { op: "del", text: "Volume" },
      { op: "add", text: "Loyalty" },
      { op: "same", text: " Discount" },
    ]);
    expect(wordDiff("A", "A + 'B C'")).toEqual([
      { op: "same", text: "A" },
      { op: "add", text: " + 'B C'" },
    ]);
  });

  it("reads an empty side as all added or all removed", () => {
    expect(wordDiff("", "A + B")).toEqual([{ op: "add", text: "A + B" }]);
    expect(wordDiff("A", "")).toEqual([{ op: "del", text: "A" }]);
  });

  it("gives up on a word diff past the cap, still keeping both texts and their shared tail", () => {
    const long = "x ".repeat(600);
    const other = "y ".repeat(600);
    expect(wordDiff(long, other)).toEqual([
      { op: "del", text: long.slice(0, -1) },
      { op: "add", text: other.slice(0, -1) },
      { op: "same", text: " " },
    ]);
  });
});

describe("the patch reader (check 6's grammar)", () => {
  it("numbers each hunk's lines from its header, and drops file headers", () => {
    const patch = [
      "--- a/pricing_rule.py",
      "+++ b/pricing_rule.py",
      "@@ -412,3 +412,4 @@",
      " def apply(rule):",
      "-    return rule",
      "+    rule.loyalty = 5",
      "+    return rule",
      "\\ No newline at end of file",
      "@@ -500 +501 @@",
      " end",
      "",
    ].join("\n");
    const hunks = parsePatch(patch);
    expect(hunks).toHaveLength(2);
    expect(hunks?.[0]?.header).toBe("@@ -412,3 +412,4 @@");
    expect(hunks?.[0]?.lines).toEqual([
      { op: "same", text: "def apply(rule):", old: 412, new: 412 },
      { op: "del", text: "    return rule", old: 413, new: null },
      { op: "add", text: "    rule.loyalty = 5", old: null, new: 413 },
      { op: "add", text: "    return rule", old: null, new: 414 },
    ]);
    expect(hunks?.[1]?.lines).toEqual([{ op: "same", text: "end", old: 500, new: 501 }]);
  });

  it("reads +++ and --- after the first body line as added and removed lines", () => {
    const hunks = parsePatch("@@ -1 +1,2 @@\n x = 1\n+++ bonus = 0.15\n--- old");
    expect(hunks?.[0]?.lines).toEqual([
      { op: "same", text: "x = 1", old: 1, new: 1 },
      { op: "add", text: "++ bonus = 0.15", old: null, new: 2 },
      { op: "del", text: "-- old", old: 2, new: null },
    ]);
  });

  it("never shows the text after a hunk header's closing @@", () => {
    const hunks = parsePatch("@@ -1 +1 @@ pay 250 extra\n-a\n+b");
    expect(hunks?.[0]?.header).toBe("@@ -1 +1 @@");
    expect(JSON.stringify(hunks)).not.toContain("250");
  });

  it("splits on CRLF as well as LF", () => {
    expect(parsePatch("@@ -1 +1 @@\r\n-a\r\n+b\r\n")?.[0]?.lines).toEqual([
      { op: "del", text: "a", old: 1, new: null },
      { op: "add", text: "b", old: null, new: 1 },
    ]);
  });

  it.each([
    ["a malformed hunk header", "@@ pay 250 extra\n+a"],
    ["a header missing its closing @@", "@@ -1 +1\n+a"],
    ["a backslash line that isn't the no-newline marker", "@@ -1 +1 @@\n+a\n\\ pay 250"],
    ["a line with no sign", "@@ -1 +1 @@\n+a\nbonus = 0.15"],
    ["a blank line inside the body", "@@ -1,2 +1,2 @@\n a\n\n b"],
    ["a diff or index line", "diff --git a/x b/x\n@@ -1 +1 @@\n+a"],
    ["file headers alone", "--- a/x\n+++ b/x"],
    ["nothing", ""],
  ])("doesn't parse %s", (_, patch) => {
    expect(parsePatch(patch)).toBeNull();
  });

  it("keeps a patch with no hunk header as one hunk", () => {
    expect(parsePatch("+a\n-b")).toEqual([
      {
        header: "",
        lines: [
          { op: "add", text: "a", old: null, new: 1 },
          { op: "del", text: "b", old: 1, new: null },
        ],
      },
    ]);
  });
});

describe("the line diff", () => {
  it("is one hunk of every line, numbered on each side it's on", () => {
    expect(lineDiff("def f(r):\n    return 0\n", "def f(r):\n    return r\n\n")).toEqual([
      {
        header: "",
        lines: [
          { op: "same", text: "def f(r):", old: 1, new: 1 },
          { op: "del", text: "    return 0", old: 2, new: null },
          { op: "add", text: "    return r", old: null, new: 2 },
          { op: "add", text: "", old: null, new: 3 },
        ],
      },
    ]);
  });

  it("reads an empty side as all added or all removed", () => {
    expect(lineDiff("", "a\nb")[0]?.lines.map((l) => l.op)).toEqual(["add", "add"]);
    expect(lineDiff("a", "")[0]?.lines).toEqual([{ op: "del", text: "a", old: 1, new: null }]);
  });

  it("past the cap, shows all removed then all added instead of hanging", () => {
    const a = Array.from({ length: 600 }, (_, i) => `a${String(i)}`).join("\n");
    const b = Array.from({ length: 600 }, (_, i) => `b${String(i)}`).join("\n");
    const ops = lineDiff(a, b)[0]?.lines.map((l) => l.op) ?? [];
    expect(ops.indexOf("add")).toBe(600);
    expect(ops).toHaveLength(1200);
  });
});

describe("the line diff past the cap", () => {
  it("keeps a long shared head and tail as they are, diffing only the middle", () => {
    const same = Array.from({ length: 600 }, (_, i) => `s${String(i)}`).join("\n");
    const ops = lineDiff(`${same}\nold\n${same}`, `${same}\nnew\n${same}`)[0]?.lines ?? [];
    expect(ops.filter((l) => l.op !== "same").map((l) => `${l.op} ${l.text}`)).toEqual([
      "del old",
      "add new",
    ]);
    expect(ops).toHaveLength(1202);
  });
});
