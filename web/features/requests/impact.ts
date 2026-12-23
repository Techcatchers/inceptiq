// Pure logic for the Impact tab (ADR 0007 §6, the approved cr-exploration design; ADR 0016's
// areas, the approved impact-areas design): which of its views get_cr_impact is in, how the
// files group, each function's state mark, the touches under the file they hop from, and each file's
// facts as words. Every figure is the API's: this only words them.
import type { StateKind } from "@/ui/state-mark";
import type {
  Area,
  Impact,
  ImpactFile,
  ImpactSymbol,
  Owner,
  Size,
  Touch,
  Why,
} from "./impact-schemas";

export type ImpactView =
  | "not_started"
  | "no_code"
  | "syncing"
  | "linking"
  | "reading"
  | "done"
  | "partial"
  | "stale"
  | "failed"
  | "refused"
  | "not_linked"
  | "text_only";

/** An area's mark in place of its state while LOGIQ reads, or when it couldn't. */
export const MARK: Partial<Record<ImpactView, StateKind>> = {
  reading: "reading",
  failed: "not_read",
  refused: "not_read",
};

/** The stage alone, before what the Linker found is read into the view. */
export type Stage = Exclude<ImpactView, "not_linked" | "text_only">;

/** "1 file", "3 files". */
export const count = (n: number, noun: string) => `${String(n)} ${noun}${n === 1 ? "" : "s"}`;

/** The repos that couldn't be read: a failed sync, or no access. */
export const unreadable = (impact: Impact) =>
  impact.systems.filter((s) => s.state === "failed" || s.state === "blocked_on_access");

const syncsDone = (impact: Impact) =>
  impact.systems.length > 0 &&
  impact.systems.every((s) => s.state !== "queued" && s.state !== "running");

/** Whether the code cards show: a repo was read, a code connection exists, or no planning one does
 * (a snapshot from before `kinds_connected`). A planning-only project never shows code's words. */
export const showsCode = (impact: Impact) =>
  impact.systems.length > 0 ||
  impact.kinds_connected.includes("code") ||
  !impact.kinds_connected.includes("planning");

/** Whether planning shows: a model was chosen, or a planning connection exists. */
export const showsPlanning = (impact: Impact) =>
  impact.planning.length > 0 || impact.kinds_connected.includes("planning");

/** A model synced since, or gone from the graph: stale too, so Explore again reads it as it is. */
const modelsMoved = (impact: Impact) => impact.planning.some((m) => m.state !== "done");

/** While it explores. Once the Linker has answered, the Explorer is next: shown as reading, so the
 * rows never go back. */
function exploringStage(impact: Impact): Stage {
  if (impact.reading === "running" || impact.link !== null) return "reading";
  // A planning-only project has no repo to sync: the models are read as last synced.
  return syncsDone(impact) || !showsCode(impact) ? "linking" : "syncing";
}

/** Where the stage is, whatever the Linker found: the exploration card's words follow this. */
export function stageOf(impact: Impact): Stage {
  if (impact.unavailable === "no_code_connection") return "no_code";
  if (impact.state === "not_started") return "not_started";
  if (impact.reading === "failed" || impact.state === "failed") return "failed";
  if (impact.reading === "unreadable") return "refused";
  if (impact.state === "exploring") return exploringStage(impact);
  if (unreadable(impact).length > 0) return "partial";
  return impact.stale || modelsMoved(impact) ? "stale" : "done";
}

/** The view the tab draws: the stage, or, once it finished, what the Linker found. */
export function viewOf(impact: Impact): ImpactView {
  const stage = stageOf(impact);
  if (stage !== "done" && stage !== "partial" && stage !== "stale") return stage;
  if (impact.link?.state === "not_linked") return "not_linked";
  if (impact.link?.state === "text_only") return "text_only";
  return stage;
}

/** The exploration card's one action, through retry_cr: Retry once LOGIQ failed, Explore again after
 * any other failure, a repo that couldn't be read, newer code, or a read with no Linker result (read
 * before the Linker, or its call failed: CR-1060; `impact_view.can_explore_again`). A refused reply
 * offers none. */
export function actionOf(impact: Impact): "retry" | "explore" | null {
  const view = stageOf(impact);
  if (view === "failed") return impact.reading === "failed" ? "retry" : "explore";
  if (view === "done" && impact.link === null) return "explore";
  return view === "partial" || view === "stale" ? "explore" : null;
}

/** LOGIQ's state mark for a function: its note, or why there's none yet. */
export function stateOf(symbol: ImpactSymbol, reading: Impact["reading"]): StateKind {
  if (symbol.note) return symbol.note.changes;
  if (reading === "done") return "ranked"; // past the cap of functions LOGIQ reads
  return reading === "running" ? "reading" : "not_read";
}

const claims = (f: ImpactFile) =>
  f.symbols.some((s) => s.note?.changes === "likely" || s.note?.changes === "unclear");

/** "Likely lands here" (text only, and snapshots from before the Linker), by repo and rank. With
 * LOGIQ's notes, a file lands when one of its functions likely changes or is unclear. Without them
 * nothing is claimed: every file holding a chosen function is listed by rank. */
export function landsIn(impact: Impact): ImpactFile[] {
  const lands =
    impact.reading === "done"
      ? (f: ImpactFile) => f.in_impact_set && claims(f)
      : (f: ImpactFile) => f.symbols.length > 0;
  return byRank(impact, impact.files).filter(lands);
}

/** Ranks are per repo: each repo's items together, in the exploration's repo order, then by rank. */
export function byRank<T extends { object: string; rank: number }>(
  impact: Impact,
  items: T[],
): T[] {
  const repo = (x: T) => impact.systems.findIndex((s) => s.object === x.object);
  return [...items].sort((a, b) => repo(a) - repo(b) || a.rank - b.rank);
}

/** Why the index found something: the Linker's terms that hit (`meaning`, from `concept`) and the
 * request's own (`words`, from `text_hit`), each de-duplicated in order. */
export function matchedBy(why: Why[]): { meaning: string[]; words: string[] } {
  const terms = (kind: Why["kind"]) => [
    ...new Set(why.flatMap((w) => (w.kind === kind ? w.terms : []))),
  ];
  return { meaning: terms("concept"), words: terms("text_hit") };
}

const TOUCH = {
  called_by: { label: "Caller", verb: "calls" },
  calls: { label: "Callee", verb: "called by" },
  contains: { label: "Class", verb: "holds" },
  // A planning model's formula references (ADR 0006): one line item reads another.
  read_by: { label: "Reader", verb: "reads" },
  reads: { label: "Input", verb: "read by" },
} as const;

export interface FileTouch {
  touch: Touch;
  label: string;
  /** "calls commission_basis": how it relates to the file's function. */
  verb: string;
  via: string;
}

/** The graph hops from this file's functions (a touch's `why[].via` is the chosen function's ref). */
export function touchesOf(file: ImpactFile, touches: Touch[]): FileTouch[] {
  const names = new Map(file.symbols.map((s) => [s.ref, s.name]));
  return touches.flatMap((touch) => {
    for (const why of touch.why) {
      const via = why.via === null ? undefined : names.get(why.via);
      // text_hit, semantic and concept say how an entry was found, not how it touches another
      if (
        via !== undefined &&
        why.kind !== "text_hit" &&
        why.kind !== "semantic" &&
        why.kind !== "concept"
      )
        return [{ touch, ...TOUCH[why.kind], via }];
    }
    return [];
  });
}

export interface Facts {
  /** Teams, then the file's top author (the first), as named in the profile when they're in it. */
  teams: string[];
  author: Owner | null;
  /** Authors nobody has placed yet: the author question asks about them. */
  unknown: number;
  tests: string | null;
  fixes: string | null;
}

/** A file's footer. Null is unmeasured, so it says nothing; an empty test list is "No tests". */
export function factsOf(file: ImpactFile): Facts {
  const authors = file.owners.filter((o) => o.kind === "author");
  return {
    teams: file.owners.filter((o) => o.kind === "team").map((o) => o.name),
    author:
      authors.find((o) => o.status !== "unknown" && o.status !== "external_not_accountable") ??
      null,
    unknown: authors.filter((o) => o.status === "unknown").length,
    tests:
      file.test_files === null
        ? null
        : file.test_files.length === 0
          ? "No tests"
          : count(file.test_files.length, "test file"),
    fixes:
      file.fix_commits_365d === null
        ? null
        : `${count(file.fix_commits_365d, "fix commit")} this year`,
  };
}

/** What LOGIQ read: "12 functions in 6 files", counting the functions with a note. */
export function readCount(impact: Impact): string {
  const read = impact.files.filter((f) => f.symbols.some((s) => s.note));
  const notes = read.flatMap((f) => f.symbols.filter((s) => s.note));
  return `${count(notes.length, "function")} in ${count(read.length, "file")}`;
}

/** The repo's short name for a file's badge: "erpnext" for kestrel-co/erpnext. */
export const repoName = (object: string) => object.slice(object.lastIndexOf("/") + 1);

/** The commit a file was explored at, from its repo's row. */
export const commitOf = (impact: Impact, object: string) =>
  impact.systems.find((s) => s.object === object)?.commit ?? null;

/** A retry sent: what the exploration and the CR looked like then, and when (ms). */
export interface RetryWait {
  signature: string;
  status: string | undefined;
  at: number;
}

/** Polls (2 s apart) a retry waits for the stage to move before it gives up. */
export const RETRY_POLLS = 10;
const POLL_MS = 2_000;

/** Where a retry stands now: still waiting (keep polling, the button pending), moved (it started),
 * or given up because the CR's status changed or the stage didn't move within RETRY_POLLS. */
export function retryState(
  wait: RetryWait | null,
  /** `at` is when Impact last loaded. */
  now: RetryWait,
): "none" | "waiting" | "moved" | "status_changed" | "timed_out" {
  if (!wait) return "none";
  if (now.signature !== wait.signature) return "moved";
  if (now.status !== wait.status) return "status_changed";
  return now.at - wait.at > RETRY_POLLS * POLL_MS ? "timed_out" : "waiting";
}

/** Why a retry gave up, finishing "It didn't start: …"; null while it waits or once it moved. */
export function retryNote(state: ReturnType<typeof retryState>, status: string): string | null {
  if (state === "status_changed")
    return `the request moved on to ${status}, so it wasn't explored again.`;
  if (state === "timed_out")
    return `the stage hadn't moved after ${String(RETRY_POLLS)} checks. Try again in a moment.`;
  return null;
}

/** What the exploration looks like now: a retry is shown pending until this moves on. */
export const signatureOf = (impact: Impact) =>
  [
    impact.state,
    impact.reading,
    impact.at,
    impact.stale,
    ...impact.systems.map((s) => s.state),
  ].join("|");

// -- ADR 0016's areas (the approved impact-areas design) ------------------------------

export interface AreaFile {
  file: ImpactFile;
  /** The area's own functions in this file, in the area's order. */
  symbols: ImpactSymbol[];
}

/** Each area with its functions grouped by file, in the area's order, resolved through `files` by
 * (object, path) and ref. A file in two areas shows in both, with only that area's functions. */
export function areaRows(impact: Impact): { area: Area; files: AreaFile[] }[] {
  return impact.areas.map((area) => ({
    area,
    files: area.files.flatMap((key) => {
      const file = impact.files.find((f) => f.object === key.object && f.path === key.path);
      const symbols = area.functions.flatMap(
        (ref) => file?.symbols.find((s) => s.ref === ref) ?? [],
      );
      return file && symbols.length > 0 ? [{ file, symbols }] : [];
    }),
  }));
}

/** An area row's one line: the Explorer's note that set the area's state, as written; before a note
 * does, the Linker's why. */
export function areaNote(area: Area, files: AreaFile[]): string {
  if (area.state === "not_read") return area.why;
  const set = files.flatMap((f) => f.symbols).find((s) => s.note?.changes === area.state);
  return set?.note?.why ?? area.why;
}

/** The request's own text hits that fall in no area, by repo then rank, each with its file. */
export function wordHits(impact: Impact): AreaFile[] {
  const inArea = new Set(impact.areas.flatMap((a) => a.functions));
  const hits = impact.files.flatMap((file) =>
    file.symbols
      .filter((s) => !inArea.has(s.ref) && s.why.some((w) => w.kind === "text_hit"))
      .map((symbol) => ({ object: file.object, rank: symbol.rank, file, symbols: [symbol] })),
  );
  return byRank(impact, hits).map(({ file, symbols }) => ({ file, symbols }));
}

const AND = new Intl.ListFormat("en-GB", { type: "conjunction" });
/** "A, B and C". */
export const andList = (items: string[]) => AND.format(items);

const ROLLUP = {
  likely: ["likely changes", "likely change"],
  unclear: ["is unclear", "are unclear"],
  unlikely: ["doesn't change", "don't change"],
} as const;

/** "1 area likely changes, 1 is unclear and 1 doesn't change.", over the server's states. Areas not
 * read are left out; with none read, there's no line. */
export function rollupLine(areas: Area[]): string | null {
  const parts = (["likely", "unclear", "unlikely"] as const)
    .map((state) => ({ state, n: areas.filter((a) => a.state === state).length }))
    .filter(({ n }) => n > 0)
    // The first part names what's counted: "1 area likely changes", then "1 is unclear".
    .map(
      ({ state, n }, i) =>
        `${i === 0 ? count(n, "area") : String(n)} ${ROLLUP[state][n === 1 ? 0 : 1]}`,
    );
  return parts.length === 0 ? null : `${andList(parts)}.`;
}

/** How the server's call sites read: "both of them tests", "all of them tests", "a test". */
function callers(size: Size): string {
  const { call_sites: n, call_sites_in_tests: tests } = size;
  const from = `called from ${count(n, "place")}`;
  if (tests === 0) return `${from} outside them`;
  if (tests === n)
    return `${from}, ${n === 1 ? "a test" : n === 2 ? "both of them tests" : "all of them tests"}`;
  return `${from}, ${String(tests)} of them ${tests === 1 ? "a test" : "tests"}`;
}

/** How much of a change, in one line: "3 functions in 1 file, called from 2 places, both of them
 * tests." The counts are the server's; this only words them. */
export function sizeLead(size: Size): string {
  const repos = Object.keys(size.commits).length;
  const where = `${count(size.functions, "function")} in ${count(size.files, "file")}${repos > 1 ? ` across ${String(repos)} repos` : ""}`;
  if (size.call_sites > 0) return `${where}, ${callers(size)}.`;
  return size.functions === 1
    ? `${where}, and nothing outside it calls it.`
    : `${where}, and nothing outside them calls them.`;
}

/** True when none of the request's own words hit the code: no symbol, file or data model has a
 * `text_hit` why (the links row says so). */
export function noWordsMatched(impact: Impact): boolean {
  const hit = (why: Why[]) => why.some((w) => w.kind === "text_hit");
  return !(
    impact.files.some((f) => hit(f.why) || f.symbols.some((s) => hit(s.why))) ||
    impact.data_models.some((m) => hit(m.why))
  );
}

/** The code's words the Linker kept, across repos, de-duplicated in order. */
export const codeTerms = (impact: Impact) => [
  ...new Set(impact.link?.repos.flatMap((r) => r.terms) ?? []),
];

/** The files How much of a change counts: those holding a chosen function LOGIQ didn't rule out, by
 * rank. Note: the server sends the count, not the list; the ledger names them only when the two
 * agree. Add `SizeOut.file_paths` if they ever differ. */
export const sizedFiles = (impact: Impact) =>
  byRank(impact, impact.files).filter(
    (f) => f.in_impact_set && f.symbols.some((s) => s.note?.changes !== "unlikely"),
  );
