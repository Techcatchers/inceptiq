// HeroUI's Avatar, house-styled: people stay neutral grey (only agents get colour). Initials come
// from ui/initials.ts. Decorative by default: the name is always written next to it.
import { AvatarFallback, AvatarRoot } from "@heroui/react";
import { cn } from "./cn";
import { initialsFor } from "./initials";

const SIZES = {
  sm: "size-5.5",
  md: "size-7",
  lg: "size-8",
};

export function Avatar({ name, size = "md" }: { name: string; size?: keyof typeof SIZES }) {
  return (
    <AvatarRoot aria-hidden="true" className={cn("bg-surface-muted rounded-full", SIZES[size])}>
      <AvatarFallback className="bg-surface-muted">
        {/* Size and colour on an inner span: HeroUI's merge drops a size next to a colour. */}
        <span
          className={cn(
            "text-ink-muted font-semibold tracking-wide",
            size === "lg" ? "text-meta" : "text-tag",
          )}
        >
          {initialsFor(name)}
        </span>
      </AvatarFallback>
    </AvatarRoot>
  );
}
