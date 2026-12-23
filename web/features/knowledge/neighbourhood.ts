// The neighbourhood laid out for ui/flow-canvas (DESIGN.md, Neighbourhood graph): what links in on
// the left, the entry in the middle, what it links to on the right, in the API's order, 6 a side and
// then "N more". Each node carries the sentence a screen reader hears. Pure, so it's tested alone.
import { formatCount } from "@/lib/numbers";
import type { FlowEdge, FlowNode } from "@/ui/flow-canvas";
import {
  browseHref,
  entryHref,
  isCode,
  kindOne,
  linkLabel,
  linkNoun,
  linkSentence,
  whereShort,
} from "./helpers";
import type { Direction, KbGroup, KbNode } from "./schemas";

/** The graph's cap: 6 a side, across that side's groups. Past 50, "N more" goes to Browse. */
const CAP = 6;
const BROWSE_PAST = 50;

function side(entry: KbNode, groups: KbGroup[], direction: Direction) {
  const mine = groups.filter((g) => g.direction === direction && g.total > 0);
  const column = direction === "in" ? 1 : 3;
  const nodes: FlowNode[] = [];
  const edges: FlowEdge[] = [];
  for (const group of mine) {
    const label = linkLabel(group.kind, direction);
    group.nodes.slice(0, CAP - nodes.length).forEach((n, i) => {
      const id = `${direction}-${group.kind}-${String(n.id)}`;
      const heading = `${label} · ${formatCount(group.total)}`;
      nodes.push({
        id,
        kind: "link",
        name: n.name,
        mono: isCode(n.kind),
        label: kindOne(n),
        system: whereShort(n),
        column,
        row: nodes.length + 1,
        href: entryHref(n.id),
        describe: linkSentence({ ...group, heuristic: n.heuristic }, entry.name),
        note: n.heuristic ? "Matched by name only" : undefined,
        ...(i === 0 && {
          heading,
          headingNarrow: direction === "in" ? `← ${heading}` : `${heading} →`,
        }),
      });
      edges.push({
        from: direction === "in" ? id : "centre",
        to: direction === "in" ? "centre" : id,
        isNew: false,
        line: n.heuristic ? "dashed" : "solid",
      });
    });
  }
  const total = mine.reduce((sum, g) => sum + g.total, 0);
  const left = total - nodes.length;
  if (left > 0) {
    const biggest = mine.reduce((a, b) => (b.total > a.total ? b : a));
    // Browse lists one group, so the link names that group's own count and kind.
    const browse = biggest.total > BROWSE_PAST;
    nodes.push({
      id: `${direction}-more`,
      kind: "more",
      name: `${formatCount(left)} more`,
      system: browse
        ? `Show all ${formatCount(biggest.total)} ${linkNoun(biggest.kind, direction)} in Browse`
        : "In Links below",
      column,
      row: nodes.length + 1,
      href: browse
        ? browseHref({ linked: { id: entry.id, edge: biggest.kind, direction } })
        : "#links",
    });
  }
  return { nodes, edges };
}

/** One hop round the entry for ui/flow-canvas: what links in on the left (column 1), the entry
 * (2), what it links to (3), in the API's order, 6 a side. An empty side takes no column. */
export function neighbourhood(entry: KbNode, groups: KbGroup[]) {
  const ins = side(entry, groups, "in");
  const outs = side(entry, groups, "out");
  const centre: FlowNode = {
    id: "centre",
    kind: "centre",
    name: entry.name,
    mono: isCode(entry.kind),
    label: `${kindOne(entry)} · this entry`,
    system: whereShort(entry),
    column: 2,
    row: 1,
  };
  return {
    nodes: [...ins.nodes, centre, ...outs.nodes],
    edges: [...ins.edges, ...outs.edges],
    /** Whether any drawn link is matched by name only: the legend names it then. */
    heuristic: [...ins.edges, ...outs.edges].some((e) => e.line === "dashed"),
    empty: ins.nodes.length + outs.nodes.length === 0,
  };
}
