// A native <select>, house-styled (the mock's control): border-strong, md radius, a chevron. Native
// is the right control inside table rows and on phones, so it isn't HeroUI's popover Select.
import type { ComponentProps } from "react";
import { cn } from "./cn";
import { ChevronDown } from "./icons";

type Props = Omit<ComponentProps<"select">, "className"> & {
  className?: string;
  /** Mono for keys and IDs typed as code. */
  mono?: boolean;
  /** Touch height, for phones. */
  touch?: boolean;
};

export function Select({ className, mono, touch, children, ...props }: Props) {
  return (
    <span className={cn("relative inline-flex w-full min-w-36 max-sm:min-w-0", className)}>
      <select
        className={cn(
          "border-border-strong bg-card text-ink text-body w-full cursor-pointer appearance-none rounded-md border pr-8 pl-2",
          "focus-visible:outline-accent focus-visible:outline-2 focus-visible:outline-offset-2",
          touch ? "h-touch" : "h-8",
          mono && "text-mono font-mono",
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        aria-hidden="true"
        className="text-ink-muted pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2"
      />
    </span>
  );
}
