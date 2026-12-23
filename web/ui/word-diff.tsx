"use client";

// A formula's diff (DESIGN.md, Diff): the old text against the new, word by word. Inline reads as one
// text with what goes struck through on danger-tint and what comes underlined on success-tint; Lines
// shows the − old line on danger-tint over the + new line on success-tint, git style, the changed
// words in danger or success inside (tint tokens only, no opacity modifiers). A toolbar slot leads
// the header row. Never colour alone: strike, underline and the signs carry it, and screen readers
// hear "Removed"/"Added". Long formulas wrap at spaces and operators. Both texts are untrusted:
// rendered as text, never HTML.
import { useState, type ReactNode } from "react";
import { cn } from "./cn";
import { breakable } from "./source-lines";
import { wordDiff, type DiffPart } from "./text-diff";
import { ToggleGroup } from "./toggle-group";

const VIEWS = [
  { id: "inline", label: "Inline" },
  { id: "lines", label: "Lines" },
] as const;

const BODY = "text-mono px-card-x py-2 font-mono break-words whitespace-pre-wrap";

function Part({ part, lines }: { part: DiffPart; lines: boolean }) {
  if (part.op === "same") return breakable(part.text);
  if (part.op === "del")
    return (
      <del
        className={cn(
          "text-danger decoration-danger rounded-xs line-through",
          !lines && "bg-danger-tint",
        )}
      >
        <span className="sr-only">Removed: </span>
        {breakable(part.text)}
      </del>
    );
  return (
    <ins
      className={cn(
        "text-success decoration-success rounded-xs underline underline-offset-2",
        !lines && "bg-success-tint",
      )}
    >
      <span className="sr-only">Added: </span>
      {breakable(part.text)}
    </ins>
  );
}

function Line({ sign, parts, tint }: { sign: "−" | "+"; parts: DiffPart[]; tint: string }) {
  return (
    <p className={cn("flex", tint)}>
      <span aria-hidden="true" className="text-ink-muted w-8 shrink-0 py-2 text-center font-mono">
        {sign}
      </span>
      <span className="sr-only">{sign === "−" ? "Before: " : "After: "}</span>
      <span className={cn(BODY, "min-w-0 flex-1 pl-0")}>
        {parts.map((p, i) => (
          // Parts are in order and may repeat text.
          <Part key={i} part={p} lines />
        ))}
      </span>
    </p>
  );
}

export function WordDiff({
  label,
  before,
  after,
  toolbar,
}: {
  /** What's compared, for the region's name: "Formula change for IQ Revenue Plan: REV01.Net Price". */
  label: string;
  before: string;
  after: string;
  /** What leads the diff's header row, before the Inline | Lines toggle (e.g. a kind tag). */
  toolbar?: ReactNode;
}) {
  const [view, setView] = useState<"inline" | "lines">("inline");
  const parts = wordDiff(before, after);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)]">
      <div className="bg-surface text-meta text-ink-muted border-hairline px-card-x flex min-h-10 flex-wrap items-center gap-x-3 gap-y-1 border-y py-1">
        {toolbar}
        <ToggleGroup label="Show the diff" items={VIEWS} selected={view} onSelect={setView} />
      </div>
      <section aria-label={label} translate="no" className="bg-card">
        {view === "inline" ? (
          <p className={BODY}>
            {parts.map((p, i) => (
              <Part key={i} part={p} lines={false} />
            ))}
          </p>
        ) : (
          <>
            {before && (
              <Line sign="−" tint="bg-danger-tint" parts={parts.filter((p) => p.op !== "add")} />
            )}
            <Line sign="+" tint="bg-success-tint" parts={parts.filter((p) => p.op !== "del")} />
          </>
        )}
      </section>
    </div>
  );
}
