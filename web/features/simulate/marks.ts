// Cell marks. Two runs' marks (ADR 0012 §12.9) also read as today's k = 3 marks, so every screen
// that counts k = 3 marks keeps working: agree as agreed, differ as majority, close_call as a split,
// and single as the weakest (`partial`), never as agreed. Simulate's Combined view reads the two-run
// mark itself (`two`, from `withMarks`). Shared by the Simulate tab's and
// the Contract page's schemas.
import { z } from "zod";
import type { Agreement } from "@/ui/agreement-mark";

const AS_TODAY = {
  agree: "agreed",
  differ: "majority",
  close_call: "disagree",
  single: "partial",
  agreed: "agreed",
  majority: "majority",
  disagree: "disagree",
} as const satisfies Record<string, Agreement>;
const MARKS = [
  "agree",
  "differ",
  "close_call",
  "single",
  "agreed",
  "majority",
  "disagree",
] as const;

export const CellAgreement = z.enum(MARKS).transform((a) => AS_TODAY[a]);
/** The mark as the API sends it, for a cell that keeps both (`withMarks`). */
export const CellMark = z.enum(MARKS);

/** Two runs' four marks (the design's §2); null on a k = 3 cell. */
export type TwoMark = "agree" | "differ" | "close_call" | "single";
const TWO = new Set<string>(["agree", "differ", "close_call", "single"]);
/** k = 3 cells carry votes; a two-run cell has none (null), see `withVotes`. */
export const CellVotes = z.number().nullable().optional();

const TWO_RUNS = 2;
/** A cell's votes: its own, else (a two-run cell) the runs that ran, else both runs. */
export const withVotes = <T extends { votes?: number | null; ran?: number }>(cell: T) => ({
  ...cell,
  votes: cell.votes ?? cell.ran ?? TWO_RUNS,
});

/** A cell with today's mark (`agreement`, as `CellAgreement`) and the two-run one (`two`). */
export const withMarks = <
  T extends { agreement: (typeof MARKS)[number]; votes?: number | null; ran?: number },
>(
  cell: T,
) => ({
  ...withVotes(cell),
  agreement: AS_TODAY[cell.agreement],
  two: TWO.has(cell.agreement) ? (cell.agreement as TwoMark) : null,
});
