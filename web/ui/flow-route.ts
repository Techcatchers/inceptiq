// The change flow's edge router (DESIGN.md, Change flow), pure so it's tested on its own: orthogonal
// paths with rounded corners, from measured node boxes. An edge between columns runs through the gap
// before the target's column, in one lane per target, so every run into a target shares its lane and
// its port and the arrowheads merge. A link within a column is a bracket along the column's left edge,
// one lane per source, never straight down through the nodes between. The canvas sizes each gap for its
// lanes (gapLanes). Note: no obstacle avoidance; a long edge's horizontal run may cross a node in a
// column it skips (row alignment in core/cr/flow.py mostly avoids it). Add routing around boxes if a
// real flow needs it.

export interface Box {
  l: number;
  r: number;
  t: number;
  b: number;
  col: number;
}

export interface Route {
  from: string;
  to: string;
  isNew: boolean;
}

type Point = [number, number];

const RADIUS = 6;
/** Lanes in a gap are LANE apart; the first run lane is RUN right of the column before the gap, the
 * first bracket lane BRACKET left of its column. A target's runs and brackets get ports PORT apart. */
const LANE = 6;
const RUN = 10;
const BRACKET = 8;
const PORT = 8;

const cy = (b: Box) => (b.t + b.b) / 2;

/** Offsets that spread `n` items around 0, `step` apart: 3 gives [-step, 0, step]. */
const spread = (i: number, n: number, step: number) => (i - (n - 1) / 2) * step;

/** An SVG path through `pts`, each inner corner rounded. */
export function roundedPath(pts: Point[]): string {
  return pts.reduce((d, [x, y], i) => {
    if (i === 0) return `M${String(x)},${String(y)}`;
    const next = pts[i + 1];
    const prev = pts[i - 1];
    if (!next || !prev) return `${d} L${String(x)},${String(y)}`;
    const ease = (from: number, to: number) =>
      Math.sign(to - from) * Math.min(RADIUS, Math.abs(to - from) / 2);
    const a: Point = [x - ease(prev[0], x), y - ease(prev[1], y)];
    const b: Point = [x + ease(x, next[0]), y + ease(y, next[1])];
    return `${d} L${String(a[0])},${String(a[1])} Q${String(x)},${String(y)} ${String(b[0])},${String(b[1])}`;
  }, "");
}

export interface Lanes {
  /** Gap g (after column g): the targets its runs enter, one lane each, in edge order. */
  runs: Map<number, string[]>;
  /** Gap g: the sources of the links within column g + 1, one lane each. Gap 0 is the left padding. */
  brackets: Map<number, string[]>;
}

/** Each gap's lanes, from each node's column. A run forward enters its target's column from the gap
 * before it; a run back enters from the gap after it. */
export function gapLanes(cols: Map<string, number>, edges: Route[]): Lanes {
  const lanes: Lanes = { runs: new Map(), brackets: new Map() };
  const add = (map: Map<number, string[]>, gap: number, id: string) => {
    const list = map.get(gap) ?? [];
    if (!list.includes(id)) list.push(id);
    map.set(gap, list);
  };
  for (const e of edges) {
    const a = cols.get(e.from);
    const b = cols.get(e.to);
    if (a === undefined || b === undefined) continue;
    if (a === b) add(lanes.brackets, b - 1, e.from);
    else add(lanes.runs, b > a ? b - 1 : b, e.to);
  }
  return lanes;
}

/** How many lanes gap `g` holds. */
export const laneCount = (lanes: Lanes, g: number) =>
  (lanes.runs.get(g)?.length ?? 0) + (lanes.brackets.get(g)?.length ?? 0);

/** Each edge as an SVG path, `d`, in the boxes' coordinates; edges to unknown nodes are skipped. */
export function routeEdges<R extends Route>(
  boxes: Map<string, Box>,
  edges: R[],
): (R & { d: string })[] {
  const all = [...boxes.values()];
  const known = edges.filter((e) => boxes.has(e.from) && boxes.has(e.to));
  const lanes = gapLanes(new Map([...boxes].map(([id, b]) => [id, b.col])), known);
  // A gap's left edge: the right of the widest box in the columns before it (a column may be empty).
  const gapLeft = (g: number) => Math.max(...all.filter((b) => b.col <= g).map((b) => b.r));
  const colLeft = (c: number) => Math.min(...all.filter((b) => b.col === c).map((b) => b.l));
  const within = (e: R) => boxes.get(e.from)?.col === boxes.get(e.to)?.col;
  /** Into one target, its runs share a port and its brackets another, PORT apart. */
  const portOf = (e: R) => {
    const kinds = new Set(known.filter((o) => o.to === e.to).map(within));
    if (kinds.size < 2) return 0;
    return within(e) ? PORT / 2 : -PORT / 2;
  };
  return known.flatMap((e) => {
    const a = boxes.get(e.from);
    const b = boxes.get(e.to);
    if (!a || !b) return [];
    const ey = cy(b) + portOf(e);
    if (a.col === b.col) {
      const lane = lanes.brackets.get(b.col - 1)?.indexOf(e.from) ?? 0;
      const x = colLeft(b.col) - BRACKET - lane * LANE;
      const sy = cy(a);
      return [
        {
          ...e,
          d: roundedPath([
            [a.l, sy],
            [x, sy],
            [x, ey],
            [b.l, ey],
          ]),
        },
      ];
    }
    const forward = b.col > a.col;
    // Out of a source, its runs spread on its side in the order of their targets, top first.
    const out = known
      .filter(
        (o) => o.from === e.from && !within(o) && (boxes.get(o.to)?.col ?? 0) > a.col === forward,
      )
      .sort((p, q) => cy(boxes.get(p.to) ?? a) - cy(boxes.get(q.to) ?? a));
    const sy = cy(a) + spread(out.indexOf(e), out.length, PORT);
    const sx = forward ? a.r : a.l;
    const ex = forward ? b.l : b.r;
    if (Math.abs(sy - ey) < 1)
      return [
        {
          ...e,
          d: roundedPath([
            [sx, sy],
            [ex, ey],
          ]),
        },
      ];
    const gap = forward ? b.col - 1 : b.col;
    const x = gapLeft(gap) + RUN + (lanes.runs.get(gap)?.indexOf(e.to) ?? 0) * LANE;
    return [
      {
        ...e,
        d: roundedPath([
          [sx, sy],
          [x, sy],
          [x, ey],
          [ex, ey],
        ]),
      },
    ];
  });
}
