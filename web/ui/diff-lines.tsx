"use client";

// A diff's lines (DESIGN.md, Diff): each hunk under its header on surface, with the old and new line
// numbers, then + on success-tint and − on danger-tint, said "Added:" and "Removed:". The body is a
// focusable, labelled region that scrolls sideways. ui/patch-diff reads a patch into hunks; ui/code-
// compare diffs two functions (ui/text-diff's lineDiff). Untrusted: rendered as text, never HTML.
import { cn } from "./cn";
import type { DiffOp, Hunk } from "./text-diff";

const ROW: Record<DiffOp, string> = {
  same: "",
  del: "bg-danger-tint",
  add: "bg-success-tint",
};
const SIGN: Record<DiffOp, string> = { same: " ", del: "−", add: "+" };
const SAID: Record<DiffOp, string> = { same: "", del: "Removed: ", add: "Added: " };
const GUTTER = "text-ink-subtle w-12 shrink-0 pr-2 text-right select-none";

export function DiffLines({
  label,
  hunks,
  className,
}: {
  label: string;
  hunks: Hunk[];
  className?: string;
}) {
  return (
    <pre
      tabIndex={0}
      role="region"
      translate="no"
      aria-label={label}
      className={cn(
        "bg-card text-mono focus-visible:outline-accent overflow-x-auto font-mono outline-none focus-visible:outline-2 focus-visible:-outline-offset-2",
        className,
      )}
    >
      <code className="grid min-w-max">
        {hunks.map((hunk, h) => (
          // Hunks are in the patch's order; two may share a header.
          <span key={h} className="contents">
            {hunk.header && (
              <span className="bg-surface text-ink-muted border-hairline block border-y px-3 py-1">
                {hunk.header}
              </span>
            )}
            {hunk.lines.map((line, i) => (
              <span key={i} className={cn("flex", ROW[line.op])}>
                <span aria-hidden="true" className={GUTTER}>
                  {line.old ?? ""}
                </span>
                <span aria-hidden="true" className={GUTTER}>
                  {line.new ?? ""}
                </span>
                <span aria-hidden="true" className="text-ink-muted w-6 shrink-0 text-center">
                  {SIGN[line.op]}
                </span>
                <span className="pr-3 whitespace-pre">
                  {SAID[line.op] && <span className="sr-only">{SAID[line.op]}</span>}
                  {line.text}
                </span>
              </span>
            ))}
          </span>
        ))}
      </code>
    </pre>
  );
}
