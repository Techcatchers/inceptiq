"use client";

// "Show more" (the card system): detail one press away, on HeroUI's Disclosure (React Aria's). The
// trigger is an accent text button with a chevron that turns when open; Enter and Space toggle it.
// It sits in a heading, unless `heading={false}`: a disclosure per list row keeps the outline clean.
// `quiet`: the trigger in ink, its label underlined on hover (a Timeline step's line is the button).
import {
  DisclosureBody,
  DisclosureContent,
  DisclosureHeading,
  DisclosureRoot,
  DisclosureTrigger,
} from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { ChevronDown } from "./icons";

export function ShowMore({
  label,
  children,
  className,
  defaultOpen,
  open,
  onOpenChange,
  heading = true,
  quiet,
  note,
}: {
  label: ReactNode;
  children: ReactNode;
  className?: string;
  defaultOpen?: boolean;
  /** Controlled, for a link elsewhere that opens it (a payout's link to its working). */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** False for a row's disclosure (the Timeline's cost steps): the trigger alone, no heading. */
  heading?: boolean;
  quiet?: boolean;
  /** Between the trigger and what it opens, shown either way (a failed step's reason). */
  note?: ReactNode;
}) {
  const trigger = (
    <DisclosureTrigger
      className={cn(
        "group/more data-[focus-visible=true]:outline-accent inline-flex w-auto items-center gap-1 justify-self-start rounded-sm p-0 outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2",
        quiet
          ? "text-ink [&_[data-label]]:decoration-1 [&_[data-label]]:underline-offset-[0.2em] hover:[&_[data-label]]:underline"
          : "text-accent hover:text-accent-strong font-medium",
      )}
    >
      {label}
      <ChevronDown
        aria-hidden="true"
        className={cn(
          "size-4 shrink-0 transition-transform group-aria-expanded/more:rotate-180 motion-reduce:transition-none",
          quiet && "text-ink-muted",
        )}
      />
    </DisclosureTrigger>
  );
  return (
    <DisclosureRoot
      defaultExpanded={defaultOpen}
      isExpanded={open}
      onExpandedChange={onOpenChange}
      className={cn("grid gap-3", className)}
    >
      {heading ? <DisclosureHeading className="m-0">{trigger}</DisclosureHeading> : trigger}
      {note}
      <DisclosureContent>
        <DisclosureBody className="p-0">{children}</DisclosureBody>
      </DisclosureContent>
    </DisclosureRoot>
  );
}
