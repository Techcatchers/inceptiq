// One node of the flow canvas (ui/flow-canvas), the Knowledge base's neighbourhood (DESIGN.md,
// Neighbourhood graph): a link to the entry, with its kind above the name, the centre that isn't a
// link, and the dashed "N more". Each node says in words what the SVG draws, so neither the line
// style nor the layout carries meaning alone.
import { Link as AriaLink } from "react-aria-components";
import { Breakable } from "./breakable";
import { cn } from "./cn";

export interface FlowNode {
  id: string;
  /** Where it lives, in meta: "ERPNext · pricing_rule.py". */
  system: string;
  /** Its name: the entry's ("calculate_commission"). */
  name: string;
  /** `centre` (the entry itself), `link` (a neighbour) and `more` (past the cap: the count in
   * accent, dashed). */
  kind: "centre" | "link" | "more";
  column: number;
  row: number;
  /** A node that opens something: the whole node is the link. */
  href?: string;
  /** A meta line above the name: its kind ("Method", "Method · this entry"). */
  label?: string;
  /** The name in mono (code). */
  mono?: boolean;
  /** What a screen reader hears after the name, in place of "Feeds X": "called by flt, matched by
   * name only". */
  describe?: string;
  /** A stacked column's group label, above this node: "Called by · 4". `headingNarrow` replaces it
   * under 40rem ("← Called by · 4"). */
  heading?: string;
  headingNarrow?: string;
  /** Italic meta under 40rem only, where the edges hide ("Matched by name only"). */
  note?: string;
}

const BOX = "relative grid min-w-0 scroll-m-4 content-start gap-0.5 rounded-md border";

function boxClass(node: FlowNode) {
  if (node.kind === "more")
    return cn(BOX, "border-border-strong text-meta border-dashed bg-transparent px-2.5 py-1.5");
  if (node.kind === "centre")
    return cn(BOX, "bg-card border-border-strong px-3 py-2.5 [&_[data-name]]:text-body");
  return cn(
    BOX,
    "bg-card border-hairline text-meta has-[a:hover]:border-border-strong px-2.5 py-1.5",
  );
}

// The node's link (React Aria's, so internal hrefs use the router: ui/providers.tsx) covers it; its
// focus ring is drawn round the node, and hover underlines the name.
const STRETCH =
  "text-ink outline-none after:absolute after:inset-0 after:rounded-md data-[hovered]:underline data-[focus-visible]:after:outline-2 data-[focus-visible]:after:outline-offset-2 data-[focus-visible]:after:outline-accent";

function Name({ node }: { node: FlowNode }) {
  if (node.kind === "more") return <span className="text-accent font-medium">{node.name}</span>;
  return (
    <span
      data-name=""
      translate={node.mono ? "no" : undefined}
      className={cn(
        "break-words",
        node.mono && "font-mono",
        node.kind === "link" ? "font-medium" : "font-semibold",
      )}
    >
      {node.mono ? <Breakable text={node.name} /> : node.name}
    </span>
  );
}

/** The name, as the node's link when it has one, with the sentence a screen reader hears after it. */
function NodeName({ node, said }: { node: FlowNode; said: string | null }) {
  if (!node.href)
    return (
      <>
        <Name node={node} />
        {said && <span className="sr-only">{said}</span>}
      </>
    );
  return (
    <AriaLink href={node.href} className={STRETCH}>
      <Name node={node} />
      {said && (
        <>
          {" "}
          <span className="sr-only">{said}</span>
        </>
      )}
    </AriaLink>
  );
}

/** Where it lives, in meta, one truncated line; and its narrow-only note. */
function NodeMeta({ node }: { node: FlowNode }) {
  return (
    <>
      {node.system && (
        <span className="text-meta text-ink-muted truncate" title={node.system}>
          {node.system}
        </span>
      )}
      {node.note && (
        <span aria-hidden="true" className="text-meta text-ink-muted italic sm:hidden">
          {node.note}
        </span>
      )}
    </>
  );
}

export function FlowNodeItem({ node, feeds }: { node: FlowNode; feeds: string[] }) {
  const said = node.describe ?? (feeds.length > 0 ? `Feeds ${feeds.join(" and ")}.` : null);
  return (
    <li data-node={node.id} className={boxClass(node)}>
      {node.label && <span className="text-meta text-ink-muted">{node.label}</span>}
      <NodeName node={node} said={said} />
      <NodeMeta node={node} />
    </li>
  );
}
