import { describe, expect, it } from "vitest";
import { gapLanes, laneCount, roundedPath, routeEdges, type Box } from "./flow-route";
import { compactColumns, type FlowNode } from "./flow-canvas";

const box = (l: number, t: number, col: number): Box => ({ l, r: l + 100, t, b: t + 40, col });

describe("the flow's edge router", () => {
  const boxes = new Map([
    ["a", box(0, 0, 1)],
    ["e", box(0, 200, 1)],
    ["b", box(200, 0, 2)],
    ["c", box(200, 100, 2)],
    ["d", box(200, 200, 2)],
  ]);

  it("draws a straight run between boxes at one height", () => {
    const [edge] = routeEdges(boxes, [{ from: "a", to: "b", isNew: true }]);
    expect(edge?.d).toBe("M100,20 L200,20");
  });

  it("turns down in the target's lane, 10px into the gap, corners rounded", () => {
    const [edge] = routeEdges(boxes, [{ from: "a", to: "c", isNew: false }]);
    expect(edge?.d).toBe("M100,20 L105,20 Q110,20 110,26 L110,114 Q110,120 116,120 L200,120");
  });

  it("merges every run into one target: one lane and one port, so one arrowhead", () => {
    const routes = routeEdges(boxes, [
      { from: "a", to: "c", isNew: true },
      { from: "e", to: "c", isNew: true },
      { from: "a", to: "d", isNew: true },
    ]);
    const [toC, fromE, toD] = routes.map((r) => r.d);
    // Both runs into c turn at x 110 and end at c's middle, 120.
    expect(toC?.endsWith("L110,114 Q110,120 116,120 L200,120")).toBe(true);
    expect(fromE?.endsWith("Q110,120 116,120 L200,120")).toBe(true);
    // d is the next target: its lane is 6px on, and a's two runs leave from ports 8px apart.
    expect(toD).toContain("Q116,");
    expect(toC?.startsWith("M100,16")).toBe(true);
    expect(toD?.startsWith("M100,24")).toBe(true);
  });

  it("brackets a link within a column along its left edge, one lane per source", () => {
    const routes = routeEdges(boxes, [
      { from: "b", to: "d", isNew: true },
      { from: "c", to: "d", isNew: true },
    ]);
    expect(routes.map((r) => r.d)).toEqual([
      "M200,20 L196,20 Q192,20 192,26 L192,214 Q192,220 196,220 L200,220",
      "M200,120 L192,120 Q186,120 186,126 L186,214 Q186,220 192,220 L200,220",
    ]);
  });

  it("gives a target's runs and brackets two ports 8px apart", () => {
    const routes = routeEdges(boxes, [
      { from: "a", to: "d", isNew: true },
      { from: "b", to: "d", isNew: true },
    ]);
    expect(routes[0]?.d.endsWith("L200,216")).toBe(true);
    expect(routes[1]?.d.endsWith("L200,224")).toBe(true);
  });

  it("goes back through the gap after the target, and skips unknown nodes", () => {
    const routes = routeEdges(boxes, [
      { from: "c", to: "a", isNew: false },
      { from: "a", to: "zz", isNew: true },
    ]);
    expect(routes).toHaveLength(1);
    expect(routes[0]?.d.startsWith("M200,120 L")).toBe(true);
    expect(routes[0]?.d.endsWith("L100,20")).toBe(true);
    expect(roundedPath([[0, 0]])).toBe("M0,0");
  });

  it("counts each gap's lanes for the canvas: runs by target, brackets by source", () => {
    const cols = new Map([
      ["req", 1],
      ["f1", 1],
      ["f2", 1],
      ["x", 2],
      ["y", 2],
    ]);
    const lanes = gapLanes(cols, [
      { from: "req", to: "f1", isNew: true },
      { from: "req", to: "f2", isNew: true },
      { from: "f1", to: "x", isNew: true },
      { from: "f2", to: "x", isNew: true },
      { from: "f2", to: "y", isNew: true },
      { from: "x", to: "y", isNew: true },
    ]);
    expect(laneCount(lanes, 0)).toBe(1);
    expect(laneCount(lanes, 1)).toBe(3);
    expect(laneCount(lanes, 2)).toBe(0);
  });
});

describe("compactColumns", () => {
  const node = (id: string, column: number) =>
    ({ id, system: "", name: id, kind: "link", column, row: 1 }) as FlowNode;
  it("drops an empty stage, so a planning flow's columns 1 and 3 become 1 and 2", () => {
    const out = compactColumns([node("a", 1), node("b", 3), node("c", 3)]);
    expect(out.map((n) => n.column)).toEqual([1, 2, 2]);
  });
  it("leaves a flow with no gap as it is", () => {
    const given = [node("a", 1), node("b", 2)];
    expect(compactColumns(given)).toBe(given);
  });
});

describe("routeEdges keeps what each edge carries", () => {
  it("passes an edge's own fields, such as its line style, through to its path", () => {
    const boxes = new Map([
      ["a", { l: 0, r: 100, t: 0, b: 40, col: 1 }],
      ["b", { l: 200, r: 300, t: 0, b: 40, col: 2 }],
    ]);
    const [route] = routeEdges(boxes, [
      { from: "a", to: "b", isNew: false, line: "dashed" as const },
    ]);
    expect(route).toMatchObject({ from: "a", to: "b", line: "dashed" });
    expect(route?.d).toBe("M100,20 L200,20");
  });
});
