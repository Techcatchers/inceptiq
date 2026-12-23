// The diff primitive's logic (ui/word-diff, ui/diff-lines): a word diff of two short texts and a line
// diff of two functions by LCS, and a unified-diff patch read into hunks with their line numbers.
// Pure, no dependency; the text stays text.

export type DiffOp = "same" | "del" | "add";

export interface DiffPart {
  op: DiffOp;
  text: string;
}

/** Words, quoted names ('Short-Term Loans'), runs of spaces and single symbols: a formula's tokens. */
export function tokens(text: string): string[] {
  return text.match(/'[^']*'|"[^"]*"|\w+|\s+|[^\w\s]/g) ?? [];
}

// Note: O(n·m) table, fine for a formula or a line; past CAP cells it shows all-removed then
// all-added instead of hanging. Swap in Myers' O(ND) if long texts ever need a real word diff.
const CAP = 250_000;

/** lcs(i, j): the longest common run of x[i:] and y[j:], in one flat table. */
function lcsTable(x: string[], y: string[]) {
  const w = y.length + 1;
  const table = new Uint32Array((x.length + 1) * w);
  const at = (i: number, j: number) => table[i * w + j] ?? 0;
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--)
      table[i * w + j] =
        x[i] === y[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
  return at;
}

type Op = [DiffOp, string];
const del = (t: string): Op => ["del", t];
const add = (t: string): Op => ["add", t];

/** The edit script that turns x into y by their LCS, item by item: kept, removed or added. Past CAP
 * cells (after the shared head and tail), the rest of x removed, then the rest of y added. */
function script(x: string[], y: string[]): Op[] {
  // The shared head and tail are kept as they are, so only the middle counts toward CAP.
  let head = 0;
  while (head < x.length && head < y.length && x[head] === y[head]) head++;
  let tail = 0;
  while (
    tail < x.length - head &&
    tail < y.length - head &&
    x[x.length - 1 - tail] === y[y.length - 1 - tail]
  )
    tail++;
  const same = (t: string): Op => ["same", t];
  return [
    ...x.slice(0, head).map(same),
    ...middle(x.slice(head, x.length - tail), y.slice(head, y.length - tail)),
    ...x.slice(x.length - tail).map(same),
  ];
}

function middle(x: string[], y: string[]): Op[] {
  if (x.length * y.length > CAP) return [...x.map(del), ...y.map(add)];
  const lcs = lcsTable(x, y);
  const out: Op[] = [];
  let i = 0;
  let j = 0;
  while (i < x.length && j < y.length) {
    const a = x[i] ?? "";
    if (a === y[j]) {
      out.push(["same", a]);
      i++;
      j++;
    } else if (lcs(i + 1, j) >= lcs(i, j + 1)) out.push(del(x[i++] ?? ""));
    else out.push(add(y[j++] ?? ""));
  }
  return [...out, ...x.slice(i).map(del), ...y.slice(j).map(add)];
}

/** The parts that turn `a` into `b`, word by word, with neighbours of the same kind merged. */
export function wordDiff(a: string, b: string): DiffPart[] {
  const out: DiffPart[] = [];
  for (const [op, text] of script(tokens(a), tokens(b))) {
    const last = out.at(-1);
    if (last?.op === op) last.text += text;
    else if (text) out.push({ op, text });
  }
  return out;
}

export interface PatchLine {
  op: DiffOp;
  text: string;
  /** The line's number before and after; null on the side it isn't on. */
  old: number | null;
  new: number | null;
}

export interface Hunk {
  header: string;
  lines: PatchLine[];
}

// The patch grammar check 6 reads (core/agents/protolab/draft_check.py), so the page never shows a
// line the server skipped: `---`/`+++` are file headers only before the first body line; a hunk
// header is exactly `@@ -a[,b] +c[,d] @@` (text after it isn't shown); `\` only as "\ No newline at
// end of file"; every other line starts with `+`, `-` or a space. Anything else doesn't parse.
const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;
const NO_NEWLINE = "\\ No newline at end of file";
const OPS: Record<string, DiffOp> = { "+": "add", "-": "del", " ": "same" };

/** A unified diff's hunks, or null when any line falls outside the grammar above. A body line
 * before any hunk header starts one hunk numbered from 1. */
export function parsePatch(text: string): Hunk[] | null {
  const hunks: Hunk[] = [];
  let old = 1;
  let now = 1;
  let body = false;
  for (const line of text.replace(/\r?\n$/, "").split(/\r?\n/)) {
    const head = HUNK.exec(line);
    if (head) {
      [old, now] = [Number(head[1]), Number(head[2])];
      hunks.push({ header: head[0], lines: [] });
      body = true;
      continue;
    }
    if (!body && /^(---|\+\+\+)/.test(line)) continue;
    if (line === NO_NEWLINE) continue;
    const op = OPS[line.charAt(0)];
    if (!op) return null; // a malformed @@, a stray \, a blank line, anything else
    if (!body) hunks.push({ header: "", lines: [] });
    body = true;
    const hunk = hunks[hunks.length - 1];
    hunk?.lines.push({
      op,
      text: line.slice(1),
      old: op === "add" ? null : old++,
      new: op === "del" ? null : now++,
    });
  }
  return hunks.some((h) => h.lines.length) ? hunks : null;
}

const linesOf = (text: string) => (text === "" ? [] : text.replace(/\r?\n$/, "").split(/\r?\n/));

/** `a` against `b`, line by line, as one hunk with every line and its old and new numbers.
 * Note: no context trimming; the generated functions are short. */
export function lineDiff(a: string, b: string): Hunk[] {
  let old = 1;
  let now = 1;
  const lines = script(linesOf(a), linesOf(b)).map(([op, text]): PatchLine => ({
    op,
    text,
    old: op === "add" ? null : old++,
    new: op === "del" ? null : now++,
  }));
  return [{ header: "", lines }];
}
