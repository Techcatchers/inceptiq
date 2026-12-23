// HeroUI's EmptyState, house-styled: a dashed placeholder box with what's missing, why, and the next
// step. It sits inside a card or a page, so it has no fill and no shadow of its own.
import { EmptyStateRoot } from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";

export function EmptyState({
  title,
  children,
  action,
  className,
}: {
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <EmptyStateRoot
      className={cn(
        "border-border-strong grid justify-items-start gap-3 rounded-md border border-dashed p-6 text-left",
        className,
      )}
    >
      <p className="text-ink font-semibold">{title}</p>
      {children && <div className="text-meta text-ink-muted max-w-[64ch]">{children}</div>}
      {action}
    </EmptyStateRoot>
  );
}
