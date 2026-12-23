// A flat tag (DESIGN.md, the tag rule: a label is never shaped like a button): surface-muted, no
// border or ring, radius sm, tag size 500, no hover. For a role, kind, source, provenance or status
// label ("Run 2's case", "Model change", "Not applied"). `quiet` is ink-muted. An optional icon leads.
import type { ReactNode } from "react";
import { cn } from "./cn";

export const FLAT_TAG =
  "bg-surface-muted text-tag inline-flex cursor-default items-center gap-1 rounded-sm px-1.5 py-px font-medium whitespace-nowrap [&_svg]:size-3 [&_svg]:shrink-0";

export function FlatTag({
  children,
  quiet,
  title,
  className,
}: {
  children: ReactNode;
  quiet?: boolean;
  title?: string;
  className?: string;
}) {
  return (
    <span title={title} className={cn(FLAT_TAG, quiet ? "text-ink-muted" : "text-ink", className)}>
      {children}
    </span>
  );
}
