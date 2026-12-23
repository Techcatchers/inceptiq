import { describe, expect, it } from "vitest";
import type { Connection } from "@/features/integrations/api";
import { ANAPLAN, CONNECTION } from "@/test/fixtures";
import { usedLabel } from "./ReadsChips";

// The fixtures are the API's declared shape; the parser always adds `sync.resources` and `missing`.
const as = (c: typeof CONNECTION, resources: string[]): Connection =>
  ({ ...c, sync: { resources: {} }, missing: [], scope: { all: false, resources } }) as Connection;

describe("usedLabel", () => {
  const refs = (ANAPLAN.resources ?? []).map((r) => r.ref);

  it("names a single resource, never its raw ref", () => {
    expect(usedLabel(as(ANAPLAN, refs.slice(0, 1)))).toEqual({ text: "Comp Plan", mono: false });
  });

  it("counts several with the catalog's noun", () => {
    expect(usedLabel(as(ANAPLAN, refs.slice(0, 3)))).toEqual({ text: "3 models", mono: false });
  });

  it("falls back to the ref, in mono, when the resource isn't listed", () => {
    expect(usedLabel(as({ ...CONNECTION, resources: [] }, ["acme/x"]))).toEqual({
      text: "acme/x",
      mono: true,
    });
  });

  it("says nothing when nothing is used", () => {
    expect(usedLabel(as(ANAPLAN, []))).toBeNull();
  });
});
