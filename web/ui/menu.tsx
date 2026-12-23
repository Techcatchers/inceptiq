"use client";

// HeroUI's Dropdown (React Aria's MenuTrigger) as INCEPTIQ's menu: the avatar menu and the phone nav. Arrow keys, Home, End and typeahead come from React Aria. Floating shadow (its ring
// the edge, no border), md radius (DESIGN.md). An optional header (who's signed in) sits above the items.
import {
  DropdownItem,
  DropdownMenu,
  DropdownPopover,
  DropdownRoot,
  DropdownSection,
  DropdownTrigger,
} from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { Check, type LucideIcon } from "./icons";

export interface MenuEntry {
  id: string;
  label: ReactNode;
  /** Plain text for typeahead and screen readers. */
  textValue: string;
  href?: string;
  icon?: LucideIcon;
  /** Marks the current choice with a check (the phone nav's current page). */
  current?: boolean;
  onAction?: () => void;
}

interface Props {
  /** The trigger's accessible name, e.g. "Account: Sofia Lindqvist". */
  label: string;
  trigger: ReactNode;
  triggerClassName?: string;
  header?: ReactNode;
  sections: { label: string; items: MenuEntry[] }[];
  align?: "start" | "end";
}

function Entry({ item }: { item: MenuEntry }) {
  const Icon = item.icon;
  return (
    <DropdownItem
      id={item.id}
      textValue={item.textValue}
      {...(item.href && { href: item.href })}
      className="text-body data-[hovered=true]:bg-surface-muted data-[focused=true]:bg-surface-muted flex min-h-9 items-center gap-2 rounded-sm px-3 py-1"
    >
      {Icon && <Icon aria-hidden="true" className="text-ink-muted size-4" />}
      {item.label}
      {item.current && (
        <>
          <Check aria-hidden="true" className="ml-auto size-3.5" />
          <span className="sr-only"> (current)</span>
        </>
      )}
    </DropdownItem>
  );
}

export function Menu({
  label,
  trigger,
  triggerClassName,
  header,
  sections,
  align = "start",
}: Props) {
  const all = sections.flatMap((section) => section.items);
  return (
    <DropdownRoot>
      <DropdownTrigger
        aria-label={label}
        className={cn(
          "text-ink data-[hovered=true]:bg-surface-muted inline-flex h-8 items-center gap-1 rounded-sm px-2",
          "data-[focus-visible=true]:outline-accent data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2",
          triggerClassName,
        )}
      >
        {trigger}
      </DropdownTrigger>
      <DropdownPopover
        placement={`bottom ${align}`}
        className="bg-card shadow-floating max-tablet:w-[calc(100vw-1rem)] min-w-56 rounded-md p-1"
      >
        {header}
        <DropdownMenu
          aria-label={label}
          className="gap-0.5 p-0"
          onAction={(key) => all.find((item) => item.id === key)?.onAction?.()}
        >
          {sections.map((section, index) => (
            <DropdownSection
              key={section.label}
              aria-label={section.label}
              className={cn(index > 0 && "border-hairline mt-1 border-t pt-1")}
            >
              {section.items.map((item) => (
                <Entry key={item.id} item={item} />
              ))}
            </DropdownSection>
          ))}
        </DropdownMenu>
      </DropdownPopover>
    </DropdownRoot>
  );
}
