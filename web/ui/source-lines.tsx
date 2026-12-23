// The cited source as PROTOLAB was sent it (DESIGN.md, Code compare's Cited source): its label in a
// surface header, then the lines with their numbers and the cited ones on surface-muted, in a focusable
// region that scrolls sideways. A formula wraps instead, at spaces and operators, so a long one never
// hides past the card's edge; an empty one says so. Untrusted text: shown as text, never HTML.
import { Fragment } from "react";
import { cn } from "./cn";

export interface Source {
  /** The path, truncated directory-first, and its commit. */
  label: string;
  /** The label's hover: a relative revision time's exact moment. */
  title?: string;
  startLine: number;
  text: string;
  /** The cited line numbers, shaded. */
  cited: number[];
  /** A formula: its lines wrap instead of scrolling sideways, and empty it says "(empty formula)". */
  formula?: boolean;
}

export const HEADER =
  "bg-surface text-meta text-ink-muted border-hairline flex h-10 min-w-0 items-center gap-2 border-b px-3";
export const BODY =
  "bg-card text-mono focus-visible:outline-accent overflow-x-auto py-2 font-mono outline-none focus-visible:outline-2 focus-visible:-outline-offset-2";

/** The text with a break opportunity after each operator, for a formula written without spaces
 * ('Accounts Payable'+'Bonds Outstanding'). Still text: <wbr> carries no content. */
export function breakable(text: string) {
  return text.split(/(?<=[+\-*/,=<>&|(])/).map((piece, i) => (
    // Pieces are in order and may repeat.
    <Fragment key={i}>
      {piece}
      <wbr />
    </Fragment>
  ));
}

export function SourceLines({
  system,
  source,
  className,
  tag,
}: {
  system: string;
  source: Source;
  className?: string;
  /** A tag that leads the label: "Today". */
  tag?: string;
}) {
  const lines = source.text.split("\n");
  return (
    <section className={cn("border-hairline min-w-0", className)} aria-label="Cited source lines">
      <p className={HEADER}>
        {tag && (
          <span className="text-tag bg-surface-muted text-ink shrink-0 rounded-sm px-1.5 font-medium">
            {tag}
          </span>
        )}
        <span className="truncate" translate="no" title={source.title}>
          {source.label}
        </span>
      </p>
      <pre tabIndex={0} role="region" aria-label={`Cited source for ${system}`} className={BODY}>
        <code>
          {source.text.trim() === "" ? (
            <span className="text-ink-muted block pr-3 pl-12">
              {source.formula ? "(empty formula)" : "(empty)"}
            </span>
          ) : (
            lines.map((line, i) => {
              const n = source.startLine + i;
              const cited = source.cited.includes(n);
              return (
                <span key={n} className={cn("flex", cited && "bg-surface-muted")}>
                  <span
                    aria-hidden="true"
                    className="text-ink-subtle w-12 shrink-0 pr-3 text-right select-none"
                  >
                    {n}
                  </span>
                  {source.formula ? (
                    <span className="min-w-0 flex-1 pr-3 break-words whitespace-pre-wrap">
                      {breakable(line)}
                    </span>
                  ) : (
                    <span className="pr-3 whitespace-pre">{line}</span>
                  )}
                </span>
              );
            })
          )}
        </code>
      </pre>
    </section>
  );
}
