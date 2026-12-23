import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FlowCanvas, type FlowEdge, type FlowNode } from "./flow-canvas";

// The Knowledge base's neighbourhood (ADR 0017 §9): the canvas, links for nodes, the
// edge style set by `line`, and stacked columns with group labels.
const NODES: FlowNode[] = [
  {
    id: "in",
    kind: "link",
    name: "SellingController",
    label: "Class",
    system: "selling_controller.py L18",
    mono: true,
    column: 1,
    row: 1,
    href: "/knowledge/?node=201",
    describe: "contains calculate_commission",
    heading: "Contained in · 1",
    headingNarrow: "← Contained in · 1",
  },
  {
    id: "centre",
    kind: "centre",
    name: "calculate_commission",
    label: "Method · this entry",
    system: "selling_controller.py L259",
    column: 2,
    row: 1,
  },
  {
    id: "out",
    kind: "link",
    name: "flt",
    label: "Function",
    system: "numbers.ts L3",
    column: 3,
    row: 1,
    href: "/knowledge/?node=301",
    describe: "called by calculate_commission, matched by name only",
    note: "Matched by name only",
  },
  {
    id: "more",
    kind: "more",
    name: "3 more",
    system: "In Links below",
    column: 3,
    row: 2,
    href: "#links",
  },
];
const EDGES: FlowEdge[] = [
  { from: "in", to: "centre", isNew: false, line: "solid" },
  { from: "centre", to: "out", isNew: false, line: "dashed" },
];

describe("the flow canvas", () => {
  it("isn't a tab stop and has no arrow-key help; each node is a link with its sentence", () => {
    render(<FlowCanvas id="n" label="Links in and out" nodes={NODES} drawn={EDGES} />);
    const canvas = screen.getByRole("group", { name: "Links in and out" });
    expect(canvas).not.toHaveAttribute("tabindex");
    expect(canvas).not.toHaveAttribute("aria-describedby");
    expect(
      within(canvas).getByRole("link", { name: "SellingController contains calculate_commission" }),
    ).toHaveAttribute("href", "/knowledge/?node=201");
    expect(within(canvas).getByRole("link", { name: /3 more/ })).toHaveAttribute("href", "#links");
    // The centre is the entry itself, not a link.
    expect(within(canvas).getAllByRole("link")).toHaveLength(3);
    expect(screen.getByText("Contained in · 1")).toBeInTheDocument();
    expect(screen.getByText("← Contained in · 1")).toBeInTheDocument();
    expect(screen.getByText("Matched by name only")).toHaveAttribute("aria-hidden", "true");
  });

  it("stacks each column, in to out, in the DOM", () => {
    const { container } = render(<FlowCanvas id="n" label="Links" nodes={NODES} drawn={EDGES} />);
    const order = [...container.querySelectorAll("[data-node]")].map((el) =>
      el.getAttribute("data-node"),
    );
    expect(order).toEqual(["in", "centre", "out", "more"]);
  });

  it("draws a `line` edge thin, solid or dashed, whatever isNew says", () => {
    const { container } = render(
      <FlowCanvas
        id="n"
        label="Links"
        nodes={NODES.slice(0, 2)}
        drawn={[{ from: "in", to: "centre", isNew: true, line: "dashed" }]}
      />,
    );
    // jsdom measures every box at 0, so the one edge is drawn as a point; its style is what's tested.
    const path = container.querySelector("svg path:not(marker path)");
    expect(path?.getAttribute("class")).toContain("stroke-ink-subtle");
    expect(path?.getAttribute("class")).toContain("[stroke-dasharray:4_3]");
    expect(path?.getAttribute("class")).not.toContain("stroke-2");
  });
});
