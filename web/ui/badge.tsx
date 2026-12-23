// An outlined label in tag type ("First party", "Roadmap", "Setting up"), on HeroUI's Chip: an inline
// pill. The type size and colour sit on an inner span, because HeroUI merges the root's className with
// its default theme, which drops a size next to a colour.
import { Chip } from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";

export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <Chip
      className={cn(
        "border-hairline bg-card rounded-full border px-2 py-0.5 whitespace-nowrap",
        className,
      )}
    >
      <span className="text-tag text-ink-muted inline-flex items-center gap-1 leading-tight font-medium [&_svg]:size-3">
        {children}
      </span>
    </Chip>
  );
}
