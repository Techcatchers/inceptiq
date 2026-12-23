import { describe, expect, it } from "vitest";
import { stored } from "@/test/cr-suggest-api";
import {
  neighbour,
  rowDescription,
  suggestionsNote,
  suggestionsView,
  touchKind,
} from "./suggest-helpers";

const ready = stored();

describe("suggest helpers", () => {
  it("read every planning kind as planning, and files and functions as themselves", () => {
    expect(["model", "module", "line_item", "other"].map(touchKind)).toEqual(
      Array(4).fill("planning"),
    );
    expect(touchKind("file")).toBe("file");
    expect(touchKind("function")).toBe("function");
  });

  it("describe a row by its tag and every entry, or the tag alone", () => {
    expect(rowDescription("Config value", [])).toBe("Config value.");
    expect(rowDescription("Policy rule", [{ kind: "file", label: "a/b.py", parent: null }])).toBe(
      "Policy rule. Touches a/b.py.",
    );
  });

  it("move focus to the next row still offered, else the one before, else nowhere", () => {
    const all = () => true;
    expect(neighbour(["a", "b", "c"], "b", all)).toBe("c");
    expect(neighbour(["a", "b", "c"], "c", (id) => id !== "c")).toBe("b");
    expect(neighbour(["a", "b"], "b", (id) => id !== "a" && id !== "b")).toBeNull();
  });

  it("choose what Home shows", () => {
    const base = {
      data: ready,
      pending: false,
      shown: 5,
      noneLeft: false,
      hasRequests: true,
      canEdit: true,
    };
    expect(suggestionsView(base)).toBe("list");
    expect(suggestionsView({ ...base, shown: 0, noneLeft: true })).toBe("list");
    expect(suggestionsView({ ...base, shown: 0, noneLeft: true, canEdit: false })).toBe("list");
    const first = { ...base, hasRequests: false, shown: 0 };
    expect(suggestionsView({ ...first, data: undefined, pending: true })).toBe("loading");
    expect(suggestionsView({ ...first, data: undefined })).toBe("none");
    expect(suggestionsView({ ...first, data: stored({ state: "preparing" }) })).toBe("preparing");
    // Never examples: an editor gets the empty section, a viewer nothing.
    expect(suggestionsView({ ...first, data: stored({ state: "failed" }) })).toBe("empty");
    expect(suggestionsView({ ...first, data: stored({ state: "ready" }), canEdit: false })).toBe(
      "none",
    );
    expect(suggestionsView({ ...first, data: stored({ state: "failed" }), noneLeft: true })).toBe(
      "list",
    );
  });

  it("show an editor with requests and none stored the empty section, and a viewer nothing", () => {
    const states = ["ready", "preparing", "failed"] as const;
    const editor = { pending: false, shown: 0, noneLeft: false, hasRequests: true, canEdit: true };
    for (const state of states) {
      const data = stored({ state, generated_at: null, items: [] });
      expect(suggestionsView({ ...editor, data })).toBe("empty");
      expect(suggestionsView({ ...editor, data, canEdit: false })).toBe("none");
    }
    // Still nothing while it loads or after the read failed.
    expect(suggestionsView({ ...editor, data: undefined, pending: true })).toBe("none");
    expect(suggestionsView({ ...editor, data: undefined })).toBe("none");
  });

  it("pick the most pressing note", () => {
    const quiet = { rowNote: null, refreshError: null, busy: false, noneLeft: false };
    expect(suggestionsNote(ready, quiet)).toBeNull();
    expect(suggestionsNote(ready, { ...quiet, rowNote: "Row", busy: true })).toBe("Row");
    expect(suggestionsNote(ready, { ...quiet, refreshError: "Down." })).toBe(
      "The refresh didn't start. Down.",
    );
    expect(suggestionsNote(ready, { ...quiet, noneLeft: true })).toMatch(/^No suggestions left/);
  });

  it("say, in the empty section, none yet, preparing, a failed run, or a refresh that didn't start", () => {
    const quiet = { rowNote: null, refreshError: null, busy: false, noneLeft: false, empty: true };
    const none = stored({ generated_at: null, items: [] });
    expect(suggestionsNote(none, quiet)).toBe(
      "No suggestions yet. Refresh to prepare some from your connected systems.",
    );
    expect(suggestionsNote(none, { ...quiet, busy: true })).toBe(
      "Preparing suggestions from your data…",
    );
    expect(suggestionsNote(stored({ state: "failed", items: [] }), quiet)).toBe(
      "Suggestions from your data couldn't be prepared this time. You can try again.",
    );
    expect(suggestionsNote(none, { ...quiet, refreshError: "Down." })).toBe(
      "The refresh didn't start. Down.",
    );
  });

  it("omits the failed-time note when generated_at is null (first run, nothing stored yet)", () => {
    // Boundary: state failed + failed_at present + generated_at null → no previous set exists,
    // so the "failed at X" message must not render (it references the nonexistent earlier time).
    const noSet = {
      state: "failed" as const,
      generated_at: null,
      failed_at: "2026-11-14T16:40:00Z",
      items: [],
    };
    const quiet = { rowNote: null, refreshError: null, busy: false, noneLeft: false };
    expect(suggestionsNote(noSet, quiet)).toBeNull();
    // With noneLeft it falls through to the noneLeft copy, not the failed-time copy.
    expect(suggestionsNote(noSet, { ...quiet, noneLeft: true })).toMatch(/^No suggestions left/);
  });
});
