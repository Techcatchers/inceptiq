// Pure logic for Impact's planning cards (ADR 0016 §7, as amended; the code cards'):
// which areas each model's card holds, each line item's state mark, what the area's line
// items touch, and the server's counts as words. Every figure is the API's: this only words them.
import type { StateKind } from "@/ui/state-mark";
import { andList, count } from "./impact";
import type { PlanItem, PlanSize, PlanSystem, Unmeasured } from "./impact-plan-schemas";
import type { Area, Impact } from "./impact-schemas";

/** The code cards' Impact: only the areas the Linker named in code (an area in both kinds shows in
 * both, as a file in two areas does). */
export const codeSide = (impact: Impact): Impact => ({
  ...impact,
  areas: impact.areas.filter((a) => a.kinds.includes("code")),
});

export interface ModelArea {
  area: Area;
  /** The area's own line items in this model, in the model's rank order. */
  items: PlanItem[];
}

/** The planning areas with a line item in this model, in the Linker's order, each with this model's
 * own state (`AreaOut.state` is code's): an area in two models can read differently in each. */
export function modelAreas(model: PlanSystem, impact: Impact): ModelArea[] {
  const state = new Map(model.areas.map((a) => [a.n, a.state]));
  return impact.areas
    .filter((a) => a.kinds.includes("planning"))
    .map((area) => ({
      area: { ...area, state: state.get(area.n) ?? "not_read" },
      items: model.items.filter((i) => i.areas.includes(area.n)),
    }))
    .filter(({ items }) => items.length > 0);
}

/** Planning-only areas with no line item chosen (the Linker named a model that isn't among those
 * read, or its line items ranked out): they show on their own, Not read, never in a model's card,
 * since the API doesn't say which model the Linker named. */
export const unplacedAreas = (impact: Impact) =>
  impact.areas.filter((a) => !a.kinds.includes("code") && a.line_items.length === 0);

/** Line items the request's words or meaning chose alone, outside every area. */
export const outsideAreas = (model: PlanSystem) => model.items.filter((i) => i.areas.length === 0);

/** LOGIQ's mark for a line item: its note, or why there's none yet. */
export function itemState(item: PlanItem, reading: Impact["reading"]): StateKind {
  if (item.note) return item.note.changes;
  return reading === "running" ? "reading" : "not_read";
}

/** A model area's one line: the Explorer's note that set its state, as written; else the Linker's
 * why (as `areaNote`). */
export function modelAreaNote({ area, items }: ModelArea): string {
  if (area.state === "not_read") return area.why;
  return items.find((i) => i.note?.changes === area.state)?.note?.why ?? area.why;
}

/** "4 line items" in "Pricing", or in "2 modules": only `where` is the model's own name. */
export function itemsWhere(items: PlanItem[]): { what: string; where: string } {
  const modules = [...new Set(items.map((i) => i.module))];
  const [one] = modules;
  return {
    what: count(items.length, "line item"),
    where: modules.length === 1 && one ? one : count(modules.length, "module"),
  };
}

/** "Reads 2 line items · read by 1 · 12 downstream in 3 modules": the server's counts, worded. */
export function itemLinks(item: PlanItem): string {
  const parts = [
    item.reads > 0 && `Reads ${count(item.reads, "line item")}`,
    item.read_by > 0 &&
      `${item.reads > 0 ? "read" : "Read"} by ${count(item.read_by, "line item")}`,
    item.downstream > 0 &&
      `${String(item.downstream)} downstream in ${count(item.downstream_modules, "module")}`,
  ].filter((p) => p !== false);
  return parts.length > 0 ? parts.join(" · ") : "Reads no line item, and none reads it";
}

export interface ItemTouch {
  ref: string;
  module: string;
  name: string;
  /** Reader: it reads the area's line item; Input: the area's line item reads it. */
  label: "Reader" | "Input";
  verb: "reads" | "read by";
  /** The name of the line item it hops from. */
  via: string;
}

/** The model's touches that hop from these line items, directly or through another touch (the API
 * walks two hops). */
export function itemTouches(model: PlanSystem, items: PlanItem[]): ItemTouch[] {
  const names = new Map(items.map((i) => [i.ref, i.name]));
  const out: ItemTouch[] = [];
  // Two passes: a second hop's `via` is a first hop's ref.
  for (let pass = 0; pass < 2; pass++) {
    for (const t of model.touches) {
      if (names.has(t.ref)) continue;
      const why = t.why.find((w) => names.has(w.via));
      if (!why) continue;
      const reader = why.kind === "reads";
      out.push({
        ref: t.ref,
        module: t.module,
        name: t.name,
        label: reader ? "Reader" : "Input",
        verb: reader ? "reads" : "read by",
        via: names.get(why.via) ?? "",
      });
      names.set(t.ref, t.name);
    }
  }
  return out;
}

const them = (n: number) => (n === 1 ? "it" : "them");

/** How much of a change in a model, in one line: "4 line items in 2 modules, read by 3 line items
 * outside them, 12 downstream in all." */
export function planSizeLead(size: PlanSize): string {
  const where = `${count(size.line_items, "line item")} in ${count(size.modules, "module")}`;
  if (size.readers === 0)
    return `${where}, and nothing outside ${them(size.line_items)} reads ${them(size.line_items)}.`;
  const further =
    size.downstream > size.readers ? `, ${String(size.downstream)} downstream in all` : "";
  return `${where}, read by ${count(size.readers, "line item")} outside ${them(size.line_items)}${further}.`;
}

const UNMEASURED: Record<Unmeasured, string> = {
  owners: "owners",
  test_gap: "tests",
  churn_365d: "churn",
  defect_history: "fix history",
  coordination: "coordination",
};

/** "Owners, tests and churn": the risk factors a model has no measure for, in a fixed order. */
export const unmeasuredWords = (factors: Unmeasured[]) => {
  const words = (Object.keys(UNMEASURED) as Unmeasured[])
    .filter((f) => factors.includes(f))
    .map((f) => UNMEASURED[f]);
  const text = andList(words);
  return text.charAt(0).toUpperCase() + text.slice(1);
};
