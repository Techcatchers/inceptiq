"use client";

// The code compare (DESIGN.md, Code compare): the generated function as one git-style diff, today
// against after (no Today | After toggle), with a run picker and the code hash, in a
// focusable, labelled region that scrolls sideways. One pane, full width: the cited source is its own
// tab beside it (ui/source-lines), never a second pane. The run is the caller's, so
// a run picker elsewhere on the page stays in step. The text is untrusted: shown as text, never HTML.
import { useMemo } from "react";
import { cn } from "./cn";
import { DiffLines } from "./diff-lines";
import { Select } from "./select";
import { BODY, HEADER } from "./source-lines";
import { lineDiff } from "./text-diff";

export interface CodeRun {
  /** "Run 1 · sets the figures". */
  label: string;
  today: string;
  after: string;
  /** The code hash, shown short. */
  hash: string;
}

export function CodeCompare({
  system,
  runs,
  run,
  onRun,
}: {
  /** The system's name, for the region's label. */
  system: string;
  runs: CodeRun[];
  run: number;
  onRun: (run: number) => void;
}) {
  const shown = runs[run] ?? runs[0];
  const hunks = useMemo(() => lineDiff(shown?.today ?? "", shown?.after ?? ""), [shown]);
  return (
    <div className="border-hairline grid grid-cols-[minmax(0,1fr)] border-t">
      <section className="min-w-0" aria-label="Generated functions">
        <div className={cn(HEADER, "h-auto min-h-10 flex-wrap py-1")}>
          {runs.length > 1 && (
            <Select
              aria-label={`Run, for ${system}'s sandbox code`}
              className="w-auto min-w-0"
              value={String(run)}
              onChange={(e) => {
                onRun(Number(e.target.value));
              }}
            >
              {runs.map((r, i) => (
                // A run is its position; two may share a code hash.
                <option key={i} value={i}>
                  {r.label}
                </option>
              ))}
            </Select>
          )}
          {/* Visual only: each line says "Removed:" or "Added:" to a screen reader. */}
          <span aria-hidden="true">− today · + after</span>
          {shown && (
            <code translate="no" className="ml-auto font-mono" title={shown.hash}>
              {shown.hash.slice(0, 7)}
            </code>
          )}
        </div>
        <DiffLines
          label={`Generated function for ${system}, today against after`}
          hunks={hunks}
          className={BODY}
        />
      </section>
      <p className="text-meta text-ink-muted border-hairline px-card-x border-t py-2">
        The only numbers in the code are 0, 1 and −1. Every other value is a parameter with a
        source.
      </p>
    </div>
  );
}
