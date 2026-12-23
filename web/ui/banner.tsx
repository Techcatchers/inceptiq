// HeroUI's Alert as INCEPTIQ's banner (the shared ErrorAlert of PRD 12 §5): a tint, an icon, a title,
// what still works, and the recovery. No side borders (DESIGN.md). `danger` and `warning` announce
// themselves (role="alert"); `neutral` and `success` don't. `row` puts the actions on the right, for a
// standing banner under the top bar (the project banner): it's a labelled region, not an alert, so it
// isn't announced again on every page it stays on. `id`, `focusRef` and `tabIndex`: a banner a form's
// fields point at (aria-errormessage) and that focus moves to (tabIndex -1, a ring on keyboard focus).
import { AlertContent, AlertRoot } from "@heroui/react";
import type { ReactNode, Ref } from "react";
import { cn } from "./cn";
import { CircleCheck, CircleX, Info, TriangleAlert, type LucideIcon } from "./icons";

const TONES = {
  danger: { icon: CircleX, box: "bg-danger-tint border-transparent", ink: "text-danger" },
  warning: { icon: TriangleAlert, box: "bg-warning-tint border-transparent", ink: "text-warning" },
  success: { icon: CircleCheck, box: "bg-success-tint border-transparent", ink: "text-success" },
  neutral: { icon: Info, box: "bg-card border-hairline", ink: "text-ink" },
} satisfies Record<string, { icon: LucideIcon; box: string; ink: string }>;

export function Banner({
  tone,
  title,
  children,
  actions,
  icon,
  className,
  row,
  id,
  focusRef,
  tabIndex,
}: {
  tone: keyof typeof TONES;
  /** Optional when each child line carries its own lead (the no-sign-off notice). */
  title?: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
  icon?: LucideIcon;
  className?: string;
  /** Actions on the right from 40rem; `label` names the region. */
  row?: { label: string };
  id?: string;
  focusRef?: Ref<HTMLDivElement>;
  /** -1 for a banner that focus moves to. */
  tabIndex?: number;
}) {
  const { icon: ToneIcon, box, ink } = TONES[tone];
  const Icon = icon ?? ToneIcon;
  return (
    <AlertRoot
      id={id}
      ref={focusRef}
      tabIndex={tabIndex}
      role={row ? "region" : tone === "danger" || tone === "warning" ? "alert" : undefined}
      aria-label={row?.label}
      className={cn(
        "text-body grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-1 rounded-md border px-4 py-3 shadow-none",
        row && "sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:items-center",
        "focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2",
        box,
        className,
      )}
    >
      <Icon aria-hidden="true" className={cn("mt-0.5 size-4 self-start", ink)} />
      <AlertContent className="grid gap-2">
        {title && <p className={cn("font-semibold", ink)}>{title}</p>}
        {children}
        {actions && !row && <div className="mt-1 flex flex-wrap items-center gap-2">{actions}</div>}
      </AlertContent>
      {actions && row && (
        <div className="col-start-2 mt-2 flex flex-wrap items-center gap-2 sm:col-start-3 sm:mt-0">
          {actions}
        </div>
      )}
    </AlertRoot>
  );
}
