// A store tile (approved Integrations screen): a card with the plugin's category icon, name, a badge,
// one line on what it reads, the capability row, the auth line and a footer action. The capability
// row is the store's signature: the same five slots in the same place on every tile, filled or "No",
// so tiles compare like a spec sheet. It's ruled, not boxed: a box inside the card would nest cards.
// A tile is a ui/card; roadmap tiles are its muted placeholder: dashed, no fill, no row.
import type { ReactNode } from "react";
import { Card } from "./card";
import { cn } from "./cn";
import { Check, KeyRound, Pencil, type LucideIcon } from "./icons";

export interface Capability {
  name: "Config" | "Transactions" | "Probe" | "Webhooks" | "Writeback";
  /** "Yes", "Issues", "PRs"…, "Later" (not yet: no check, like "No"), or null for "No". */
  value: string | null;
}

export function CapabilityRow({ label, caps }: { label: string; caps: Capability[] }) {
  return (
    <dl aria-label={label} className="border-hairline grid grid-cols-5 border-y">
      {caps.map((cap) => {
        const Icon = cap.name === "Writeback" ? Pencil : Check;
        const has = cap.value !== null && cap.value !== "Later";
        return (
          <div
            key={cap.name}
            className="border-hairline grid min-w-0 justify-items-center gap-0.5 px-0.5 py-2 text-center not-first:border-l"
          >
            <dt className="text-tag text-ink-muted leading-tight">{cap.name}</dt>
            <dd
              className={cn(
                "text-tag inline-flex items-center gap-0.5 leading-tight",
                has ? "text-ink font-medium" : "text-ink-subtle",
              )}
            >
              {has && <Icon aria-hidden="true" className="size-3" />}
              {cap.value ?? "No"}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

interface Props {
  icon: LucideIcon;
  name: string;
  meta: ReactNode;
  badge: ReactNode;
  description: string;
  caps: Capability[] | null;
  auth: string;
  footer: ReactNode;
  /** Roadmap tiles are dashed placeholders. Every icon sits on the neutral tint: no black fills. */
  variant: "available" | "roadmap";
}

export function StoreTile({
  icon: Icon,
  name,
  meta,
  badge,
  description,
  caps,
  auth,
  footer,
  variant,
}: Props) {
  return (
    <li className="grid min-w-0">
      <Card
        variant={variant === "roadmap" ? "muted" : "default"}
        className="grid grid-rows-[auto_auto_1fr_auto_auto] gap-3 px-5 pt-4"
      >
        <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-3">
          <span
            aria-hidden="true"
            className="bg-surface-muted text-ink grid size-9 place-items-center rounded-md"
          >
            <Icon className="size-4" />
          </span>
          <div className="min-w-0">
            <h3 className="text-title leading-snug font-semibold">{name}</h3>
            <p className="text-meta text-ink-muted">{meta}</p>
          </div>
          {badge}
        </div>
        <p className="text-ink-muted">{description}</p>
        {caps ? (
          <CapabilityRow label={`${name} capabilities`} caps={caps} />
        ) : (
          <p className="border-hairline text-meta text-ink-muted border-y border-dashed py-2">
            Capabilities are confirmed when it&apos;s built.
          </p>
        )}
        <p className="text-meta text-ink-muted flex items-start gap-2">
          <KeyRound aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          {auth}
        </p>
        <div className="border-hairline flex min-h-12 flex-wrap items-center justify-between gap-2 border-t py-3">
          {footer}
        </div>
      </Card>
    </li>
  );
}
