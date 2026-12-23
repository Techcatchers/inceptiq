// The flow canvas's nodes on its grid (ui/flow-canvas), the Knowledge base's neighbourhood: one stack
// per column, each node after its group label, the stacks centred on the tallest, the gaps sized for
// the wires through them.
import { cn } from "./cn";
import { laneCount, type gapLanes } from "./flow-route";
import { FlowNodeItem, type FlowNode } from "./flow-node";
import type { FlowEdge } from "./flow-canvas";

/** `n` steps of the 0.25rem spacing base. */
export const steps = (n: number) => `calc(var(--spacing) * ${String(n)})`;

/** Each column `minmax(10rem, 17rem)`: they grow into the card's width, then the canvas scrolls. Each
 * gap is 1.5rem plus 0.375rem a lane, at least 2.5rem, or 4rem when only two columns are left
 * (DESIGN.md, Neighbourhood graph). */
function gridTemplate(columns: number, lanes: ReturnType<typeof gapLanes>): string {
  const least = columns === 2 ? 16 : 10;
  return Array.from({ length: columns }, (_, i) => {
    const column = `minmax(${steps(40)}, ${steps(68)})`;
    return i === columns - 1
      ? column
      : `${column} ${steps(Math.max(least, 6 + 1.5 * laneCount(lanes, i + 1)))}`;
  }).join(" ");
}

/** A stacked column's nodes, each after its group label when it has one. */
function StackedColumn({
  column,
  nodes,
  feeds,
}: {
  column: number;
  nodes: FlowNode[];
  feeds: (node: FlowNode) => string[];
}) {
  return (
    <li style={{ gridColumn: 2 * column - 1, gridRow: 1 }} className="min-w-0 sm:self-center">
      <ul className="grid gap-2">
        {nodes.flatMap((node) => [
          ...(node.heading
            ? [
                <li
                  key={`${node.id}-h`}
                  className="text-meta text-ink-muted pt-2 font-medium first:pt-0"
                >
                  <span className={cn(node.headingNarrow && "max-sm:hidden")}>{node.heading}</span>
                  {node.headingNarrow && <span className="sm:hidden">{node.headingNarrow}</span>}
                </li>,
              ]
            : []),
          <FlowNodeItem key={node.id} node={node} feeds={feeds(node)} />,
        ])}
      </ul>
    </li>
  );
}

/** The nodes on the grid, one stack per column. */
export function FlowNodes({
  nodes,
  drawn,
  lanes,
}: {
  nodes: FlowNode[];
  drawn: FlowEdge[];
  lanes: ReturnType<typeof gapLanes>;
}) {
  const columns = Math.max(1, ...nodes.map((n) => n.column));
  const feeds = (node: FlowNode) =>
    drawn
      .filter((e) => e.from === node.id)
      .map((e) => nodes.find((n) => n.id === e.to)?.name ?? e.to);
  return (
    <ol
      className={cn(
        "relative flex flex-col gap-4 sm:grid sm:items-start sm:gap-x-0 sm:gap-y-6",
        columns > 2 ? "sm:justify-between" : "sm:justify-start",
      )}
      style={{ gridTemplateColumns: gridTemplate(columns, lanes) }}
    >
      {Array.from({ length: columns }, (_, i) => (
        <StackedColumn
          key={i + 1}
          column={i + 1}
          nodes={nodes.filter((n) => n.column === i + 1)}
          feeds={feeds}
        />
      ))}
    </ol>
  );
}
