"use client";

// The flow canvas, the Knowledge base's Neighbourhood (ADR 0017 §9): the nodes on a CSS grid, one
// stack per column centred on the tallest, its groups under their labels, and the SVG edges over them,
// measured from the node boxes with a ResizeObserver; under 40rem a stacked list with no SVG. It grows
// to its graph's height (no inner box; the page scrolls) and scrolls sideways only when the grid is
// wider than the card. An empty side takes no column, and each gap is a track sized for the wires
// routed through it (ui/flow-route). It isn't a tab stop; its nodes are links.
import type { CSSProperties } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "./cn";
import { gapLanes, laneCount, routeEdges, type Box } from "./flow-route";
import type { FlowNode } from "./flow-node";
import { FlowNodes, steps } from "./flow-nodes";

export type { FlowNode } from "./flow-node";

export interface FlowEdge {
  from: string;
  to: string;
  /** A bold 2px ink edge; otherwise dashed ink-subtle. */
  isNew: boolean;
  /** Set, the edge is 1.25px ink-subtle whatever `isNew`: solid, or dashed (4 3). The
   * neighbourhood's: resolved, or matched by name only. */
  line?: "solid" | "dashed";
}

/** Measure each node's box against the canvas, again whenever the canvas resizes. */
function useBoxes(nodes: FlowNode[]) {
  const canvas = useRef<HTMLDivElement>(null);
  const [boxes, setBoxes] = useState(new Map<string, Box>());
  useEffect(() => {
    const root = canvas.current;
    if (!root) return;
    const measure = () => {
      const origin = root.getBoundingClientRect();
      const next = new Map<string, Box>();
      for (const el of root.querySelectorAll<HTMLElement>("[data-node]")) {
        const node = nodes.find((n) => n.id === el.dataset.node);
        if (!node) continue;
        const r = el.getBoundingClientRect();
        next.set(node.id, {
          l: r.left - origin.left,
          r: r.right - origin.left,
          t: r.top - origin.top,
          b: r.bottom - origin.top,
          col: node.column,
        });
      }
      setBoxes(next);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    return () => {
      observer.disconnect();
    };
  }, [nodes]);
  return { canvas, boxes };
}

function Arrowhead({ id, className }: { id: string; className: string }) {
  return (
    <marker
      id={id}
      viewBox="0 0 8 8"
      refX="7"
      refY="4"
      markerWidth="7"
      markerHeight="7"
      orient="auto-start-reverse"
    >
      <path d="M0,0 L8,4 L0,8 z" className={className} />
    </marker>
  );
}

/** The stages that hold a node, numbered 1, 2, 3 in order: an empty stage leaves no blank column
 * for the wires to cross. */
export function compactColumns(nodes: FlowNode[]): FlowNode[] {
  const used = [...new Set(nodes.map((n) => n.column))].sort((a, b) => a - b);
  if (used.every((c, i) => c === i + 1)) return nodes;
  const at = new Map(used.map((c, i) => [c, i + 1]));
  return nodes.map((n) => ({ ...n, column: at.get(n.column) ?? n.column }));
}

/** Column 1's left padding holds its brackets' lanes: 0.75rem plus 0.375rem a lane, at least card-x. */
const leftPadding = (lanes: ReturnType<typeof gapLanes>) =>
  ({
    "--flow-pl": `max(var(--spacing-card-x), ${steps(3 + 1.5 * laneCount(lanes, 0))})`,
  }) as CSSProperties;

export function FlowCanvas({
  id,
  label,
  nodes: given,
  drawn,
  className,
}: {
  id: string;
  label: string;
  nodes: FlowNode[];
  drawn: FlowEdge[];
  className?: string;
}) {
  const nodes = useMemo(() => compactColumns(given), [given]);
  const { canvas, boxes } = useBoxes(nodes);
  const routes = routeEdges(boxes, drawn);
  const lanes = gapLanes(new Map(nodes.map((n) => [n.id, n.column])), drawn);
  return (
    <div
      data-flow-scroll=""
      className={cn("bg-surface overflow-x-auto overscroll-x-contain", className)}
    >
      <div
        ref={canvas}
        role="group"
        aria-label={label}
        style={leftPadding(lanes)}
        className="px-card-x relative py-6 outline-none sm:min-w-min sm:pl-(--flow-pl)"
      >
        <FlowEdges id={id} routes={routes} />
        <FlowNodes nodes={nodes} drawn={drawn} lanes={lanes} />
      </div>
    </div>
  );
}

function FlowEdges({ id, routes }: { id: string; routes: (FlowEdge & { d: string })[] }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      className="pointer-events-none absolute inset-0 size-full overflow-visible max-sm:hidden"
    >
      <defs>
        <Arrowhead id={`${id}-new`} className="fill-ink" />
        <Arrowhead id={`${id}-old`} className="fill-ink-subtle" />
      </defs>
      {routes.map((r) => {
        const bold = r.line === undefined && r.isNew;
        const dashed = r.line === undefined ? !r.isNew : r.line === "dashed";
        return (
          <path
            key={`${r.from}>${r.to}`}
            d={r.d}
            markerEnd={`url(#${id}-${bold ? "new" : "old"})`}
            className={cn(
              "fill-none",
              bold ? "stroke-ink stroke-2" : "stroke-ink-subtle stroke-[1.25]",
              dashed && "[stroke-dasharray:4_3]",
            )}
          />
        );
      })}
    </svg>
  );
}
