// The agreement mark (DESIGN.md, Generic Simulate and the contract): icon, count and words, never
// colour alone. 3/3 agree stays quiet in ink-muted so the exceptions draw the eye; 2/3, a split and a
// partial run are in ink, with only the icon in warning. One meta line of why may sit under it.
// Two runs' four marks: agree (CheckCheck, quiet), differ
// (ArrowLeftRight, ink 500), close_call (Split, ink 600, the icon alone in warning) and single (Box,
// ink-muted).
import type { ReactNode } from "react";
import { cn } from "./cn";
import { ArrowLeftRight, Box, CheckCheck, Split, TriangleAlert, type LucideIcon } from "./icons";

export type Agreement = "agreed" | "majority" | "disagree" | "partial";
export type TwoRunMark = "agree" | "differ" | "close_call" | "single";

const MARKS: Record<Agreement | TwoRunMark, { icon: LucideIcon; text: string; tint: string }> = {
  agree: { icon: CheckCheck, text: "text-ink-muted", tint: "" },
  differ: { icon: ArrowLeftRight, text: "text-ink font-medium", tint: "" },
  close_call: { icon: Split, text: "text-ink font-semibold", tint: "text-warning" },
  single: { icon: Box, text: "text-ink-muted", tint: "" },
  agreed: { icon: CheckCheck, text: "text-ink-muted", tint: "" },
  majority: { icon: TriangleAlert, text: "text-ink", tint: "text-warning" },
  disagree: { icon: Split, text: "text-ink font-semibold", tint: "text-warning" },
  partial: { icon: Box, text: "text-ink", tint: "text-warning" },
};

export function AgreementMark({
  agreement,
  why,
  children,
}: {
  agreement: Agreement | TwoRunMark;
  /** One meta line under the mark: why the runs differ. */
  why?: ReactNode;
  /** The label, always words: "3/3 agree", "Runs disagree", "2 of 3 ran · agree". */
  children: ReactNode;
}) {
  const { icon: Icon, text, tint } = MARKS[agreement];
  return (
    <span className="inline-grid justify-items-start gap-0.5">
      <span className={cn("text-meta inline-flex items-center gap-1", text)}>
        <Icon aria-hidden="true" className={cn("size-3.5 shrink-0", tint)} />
        {children}
      </span>
      {why && <span className="text-meta text-ink-muted">{why}</span>}
    </span>
  );
}
