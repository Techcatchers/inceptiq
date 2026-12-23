import { describe, expect, it } from "vitest";
import { KB_NEIGHBOURS, KB_NODE } from "@/test/kb-fixtures";
import { neighbourhood } from "./neighbourhood";
import type { KbGroup } from "./schemas";

const callers = (n: number, total = n): KbGroup => ({
  direction: "in",
  kind: "calls",
  total,
  nodes: Array.from({ length: n }, (_, i) => ({
    ...KB_NODE,
    id: 900 + i,
    name: `c${String(i)}`,
    heuristic: i % 2 === 0,
  })),
});

describe("the neighbourhood", () => {
  it("lays links in on the left, the entry in the middle, links out on the right", () => {
    const g = neighbourhood(KB_NODE, KB_NEIGHBOURS.groups);
    expect(g.nodes.filter((n) => n.column === 1)).toHaveLength(5);
    expect(g.nodes.find((n) => n.id === "centre")).toMatchObject({
      column: 2,
      label: "Method · this entry",
      mono: true,
    });
    expect(g.nodes.filter((n) => n.column === 3)).toHaveLength(4);
    expect(g.heuristic).toBe(true);
    expect(g.empty).toBe(false);
  });

  it("heads each group, says the link in words, and points edges the way the link reads", () => {
    const g = neighbourhood(KB_NODE, KB_NEIGHBOURS.groups);
    const first = g.nodes.find((n) => n.name === "SellingController");
    expect(first).toMatchObject({
      heading: "Contained in · 1",
      headingNarrow: "← Contained in · 1",
      describe: "contains calculate_commission",
      href: "/knowledge/?node=201",
    });
    const flt = g.nodes.find((n) => n.name === "flt");
    expect(flt).toMatchObject({
      heading: "Calls · 4",
      describe: "called by calculate_commission, matched by name only",
      note: "Matched by name only",
    });
    expect(g.edges).toContainEqual({
      from: "in-contains-201",
      to: "centre",
      isNew: false,
      line: "solid",
    });
    expect(g.edges).toContainEqual({
      from: "centre",
      to: "out-calls-301",
      isNew: false,
      line: "dashed",
    });
  });

  it("caps a side at 6, then N more to Links, or to Browse past 50", () => {
    const few = neighbourhood(KB_NODE, [callers(12, 20)]);
    const side = few.nodes.filter((n) => n.column === 1);
    expect(side).toHaveLength(7);
    expect(side.at(-1)).toMatchObject({ kind: "more", name: "14 more", href: "#links" });
    const many = neighbourhood(KB_NODE, [callers(12, 3412)]);
    expect(many.nodes.at(0)?.heading).toBe("Called by · 3,412");
    expect(many.nodes.find((n) => n.kind === "more")).toMatchObject({
      name: "3,406 more",
      system: "Show all 3,412 callers in Browse",
      href: "/knowledge/?tab=browse&linked=13835&edge=calls&dir=in",
    });
  });

  it("names the biggest group's own count when the side has several", () => {
    const reads: KbGroup = { ...callers(2, 80), kind: "reads", direction: "out" };
    const calls: KbGroup = { ...callers(6, 20), direction: "out" };
    const more = neighbourhood(KB_NODE, [calls, reads]).nodes.find((n) => n.kind === "more");
    expect(more).toMatchObject({
      name: "94 more",
      system: "Show all 80 references in Browse",
      href: "/knowledge/?tab=browse&linked=13835&edge=reads&dir=out",
    });
  });

  it("has nothing to draw with no links, and no name-only legend without one", () => {
    expect(neighbourhood(KB_NODE, []).empty).toBe(true);
    const solid = callers(2);
    solid.nodes = solid.nodes.map((n) => ({ ...n, heuristic: false }));
    expect(neighbourhood(KB_NODE, [solid]).heuristic).toBe(false);
  });
});
