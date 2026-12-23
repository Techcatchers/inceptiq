"use client";

// A code patch (DESIGN.md, Diff): a unified diff read into hunks (ui/text-diff) and shown as diff
// lines (ui/diff-lines). A patch outside check 6's grammar isn't rendered at all: it reads "This change
// didn't parse". Untrusted: rendered as text, never HTML.
import { DiffLines } from "./diff-lines";
import { Info } from "./icons";
import { parsePatch } from "./text-diff";

export function PatchDiff({ label, patch }: { label: string; patch: string }) {
  const hunks = parsePatch(patch);
  if (!hunks)
    return (
      <p className="bg-surface text-ink-muted px-card-x flex items-center gap-2 py-3">
        <Info aria-hidden="true" className="size-4 shrink-0" />
        This change didn&apos;t parse, so it isn&apos;t shown.
      </p>
    );
  return <DiffLines label={label} hunks={hunks} />;
}
