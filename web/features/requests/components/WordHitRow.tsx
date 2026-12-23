// One of the request's own text hits outside the areas (the approved impact-areas design),
// on the areas' grid: the function's name over its path, LOGIQ's state mark, its note (or why it
// wasn't read) and the words it matched. Focusable, so Show more can move focus to it.
import { Breakable } from "@/ui/breakable";
import { TextLink } from "@/ui/link";
import { StateMark } from "@/ui/state-mark";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { ordinal } from "../helpers";
import { commitOf, matchedBy, stateOf } from "../impact";
import type { Impact, ImpactFile, ImpactSymbol } from "../impact-schemas";
import { FilePath } from "./FilePath";
import { InkWords } from "./InkWords";

export function WordHitRow({
  index,
  symbol: s,
  file,
  impact,
}: {
  index: number;
  symbol: ImpactSymbol;
  file: ImpactFile;
  impact: Impact;
}) {
  const state = stateOf(s, impact.reading);
  const commit = commitOf(impact, file.object);
  const path = <FilePath path={file.path} className="text-meta" />;
  return (
    <li
      data-hit={index}
      tabIndex={-1}
      className={`border-hairline focus-visible:outline-accent border-t outline-none focus-visible:outline-2 focus-visible:-outline-offset-2 ${ROW_GRID}`}
    >
      <span className={`grid gap-0.5 ${TEXT_CELL}`}>
        <code translate="no" className="text-mono font-mono font-semibold">
          <Breakable text={s.name} />
        </code>
        <span className="flex min-w-0">
          {file.url ? (
            <TextLink
              href={file.url}
              external
              label={`${file.path}${commit ? ` at ${commit.slice(0, 7)}` : ""}, opens in a new tab`}
              className="text-ink flex min-h-6 min-w-0 items-center no-underline"
            >
              {path}
            </TextLink>
          ) : (
            path
          )}
        </span>
      </span>
      <StateMark kind={state} className={STATE_CELL} />
      <p className={`max-w-[62ch] text-pretty ${TEXT_CELL}`}>
        {s.note ? (
          <>
            <span className="font-medium">LOGIQ:</span> {s.note.why}
          </>
        ) : (
          <span className="text-ink-muted">
            Ranked {ordinal(s.rank)}, past the functions LOGIQ reads for one request.
          </span>
        )}
      </p>
      <p className={`text-meta text-ink-muted ${TEXT_CELL}`}>
        Matches your words: <InkWords words={matchedBy(s.why).words} />
      </p>
    </li>
  );
}
