// A system's role in a change (DESIGN.md, Role chip): a flat tag, an icon and the role on
// surface-muted, radius sm, with no border, so it never reads as a button. Never a
// status colour. A consumer is ink-muted. NeedChip says what must exist first.
import { cn } from "./cn";
import { ArrowRight, Box, Database, PenLine, type LucideIcon } from "./icons";

export type Role = "change_target" | "consumer" | "data_source" | "new_structure";

const ROLES: Record<Role, { icon: LucideIcon; label: string }> = {
  change_target: { icon: PenLine, label: "Change target" },
  consumer: { icon: ArrowRight, label: "Consumer · must match" },
  data_source: { icon: Database, label: "Data source" },
  new_structure: { icon: Box, label: "New structure" },
};

const CHIP =
  "bg-surface-muted text-meta inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 whitespace-nowrap";

export function RoleChip({ role }: { role: Role }) {
  const { icon: Icon, label } = ROLES[role];
  return (
    <span className={cn(CHIP, role === "consumer" ? "text-ink-muted" : "text-ink")}>
      <Icon aria-hidden="true" className="size-3 shrink-0" />
      {label}
    </span>
  );
}

/** "Needs a model change" or "Needs a schema change": the same flat tag, ink-muted, no icon. */
export function NeedChip({ change }: { change: "model" | "schema" }) {
  return <span className={cn(CHIP, "text-ink-muted")}>Needs a {change} change</span>;
}

/** "Signs off" (ADR 0014): the role chip's flat tag, in ink, never a status colour. */
export function SignsOffChip() {
  return (
    <span className={cn(CHIP, "text-ink")}>
      <PenLine aria-hidden="true" className="size-3 shrink-0" />
      Signs off
    </span>
  );
}
