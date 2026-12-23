// Impact's planning words (impact-plan.ts): the server's counts worded, touches walked from an area's
// own line items, and which areas land in which card. Against the CR-1067 shape.
import { describe, expect, it } from "vitest";
import { impactOut } from "@/test/cr1042-impact";
import { MODELS } from "@/test/cr1067-planning";
import {
  codeSide,
  itemLinks,
  itemTouches,
  modelAreas,
  planSizeLead,
  unmeasuredWords,
  unplacedAreas,
} from "./impact-plan";
import { showsCode } from "./impact";
import { Impact } from "./impact-schemas";

const [sop, ic] = MODELS;
const size = { line_items: 1, line_items_unread: 0, modules: 1, reader_modules: [] };

describe("impact-plan", () => {
  it("words a model's size from the server's counts, never deriving one", () => {
    expect(planSizeLead({ ...size, readers: 0, downstream: 0 })).toBe(
      "1 line item in 1 module, and nothing outside it reads it.",
    );
    expect(planSizeLead({ ...size, line_items: 4, modules: 2, readers: 3, downstream: 3 })).toBe(
      "4 line items in 2 modules, read by 3 line items outside them.",
    );
    expect(unmeasuredWords(["coordination", "owners"])).toBe("Owners and coordination");
  });

  it("words a line item's links, and says when it has none", () => {
    const [first] = sop?.items ?? [];
    if (!first) throw new Error("no item");
    expect(itemLinks(first)).toBe(
      "Reads 2 line items · read by 3 line items · 4 downstream in 2 modules",
    );
    expect(itemLinks({ ...first, reads: 0, read_by: 1, downstream: 0 })).toBe(
      "Read by 1 line item",
    );
    expect(itemLinks({ ...first, reads: 0, read_by: 0, downstream: 0 })).toBe(
      "Reads no line item, and none reads it",
    );
  });

  it("walks touches from the area's own items, two hops, each once", () => {
    if (!ic) throw new Error("no model");
    const [price, cost] = ic.items;
    const hop = (via: string) => ({ kind: "read_by" as const, via });
    const model = {
      ...ic,
      touches: [
        { ref: "a", module: "M", name: "A", why: [hop(price?.ref ?? "")] },
        { ref: "b", module: "M", name: "B", why: [hop("a")] },
        { ref: "c", module: "M", name: "C", why: [hop(cost?.ref ?? "")] },
      ],
    };
    const touches = itemTouches(model, price ? [price] : []);
    expect(touches.map((t) => [t.name, t.label, t.verb, t.via])).toEqual([
      ["A", "Input", "read by", "Price"],
      ["B", "Input", "read by", "A"],
    ]);
  });

  it("splits the areas: code's in the code card, a model's in its card, the rest on their own", () => {
    const planning = Impact.parse(impactOut("planning"));
    expect(showsCode(planning)).toBe(false);
    expect(unplacedAreas(planning).map((a) => a.n)).toEqual([2]);
    expect(sop && modelAreas(sop, planning).map((a) => [a.area.n, a.items.length])).toEqual([
      [0, 7],
    ]);
    const both = Impact.parse(impactOut("code_planning"));
    expect(showsCode(both)).toBe(true);
    expect(codeSide(both).areas).toHaveLength(4);
    expect(unplacedAreas(both)).toEqual([]);
  });
});
