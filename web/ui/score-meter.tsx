// The evaluator's score on a 0 to 4 level: four pips, ink for the
// score and hairline for the rest, half a pip for .5, aria-hidden; the text carries the meaning:
// "3.5 of 4" (600, tabular) and the level word, or, for a mean that isn't whole, the two orders'
// scores ("the two orders gave 3 and 4"). Never colour.
import { cn } from "./cn";

const WORDS = ["Wrong", "Mostly wrong", "Partly right", "Mostly right", "Right"];
const PIPS = 4;

/** The level's words: "Mostly right", or the two orders' scores when they differ. */
export function levelWords(scores: readonly number[]): string {
  const [a, b] = scores;
  if (a !== undefined && b !== undefined && a !== b)
    return `the two orders gave ${String(a)} and ${String(b)}`;
  return WORDS[a ?? 0] ?? "";
}

export function ScoreMeter({
  mean,
  scores,
  className,
}: {
  /** The mean of the orders that came back, 0 to 4. */
  mean: number;
  scores: readonly number[];
  className?: string;
}) {
  const fill = `${String((Math.max(0, Math.min(PIPS, mean)) / PIPS) * 100)}%`;
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-x-2 gap-y-0.5", className)}>
      <span
        aria-hidden="true"
        className="relative inline-block h-2 w-11 shrink-0 overflow-hidden"
        style={{
          // Four segments with a gap: the mask cuts the bar into pips.
          maskImage:
            "repeating-linear-gradient(90deg, currentColor 0 calc(25% - 0.125rem), transparent calc(25% - 0.125rem) 25%)",
        }}
      >
        <span className="bg-hairline absolute inset-0" />
        <span className="bg-ink absolute inset-y-0 left-0" style={{ width: fill }} />
      </span>
      <span className="font-semibold tabular-nums">
        {mean} of {PIPS}
      </span>
      <span className="text-meta text-ink-muted">{levelWords(scores)}</span>
    </span>
  );
}
