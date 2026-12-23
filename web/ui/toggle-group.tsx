"use client";

// The toggle group (DESIGN.md) on HeroUI's ToggleButtonGroup: items on surface
// inside a hairline border; the selected one on the card tone with a border-strong ring and a check, so the
// choice isn't colour alone. One item is always selected. `fill`: below 40rem it spans the row, its
// items equal columns at the touch height (the database form's engine). `describedBy`: a hint.
import { ToggleButtonGroupRoot, ToggleButtonRoot } from "@heroui/react";
import { cn } from "./cn";
import { Check } from "./icons";

export function ToggleGroup<T extends string>({
  label,
  items,
  selected,
  onSelect,
  fill,
  describedBy,
  disabled,
}: {
  label: string;
  items: readonly { id: T; label: string }[];
  selected: T;
  onSelect: (id: T) => void;
  fill?: boolean;
  describedBy?: string;
  disabled?: boolean;
}) {
  return (
    <ToggleButtonGroupRoot
      aria-label={label}
      aria-describedby={describedBy}
      isDisabled={disabled}
      selectionMode="single"
      disallowEmptySelection
      selectedKeys={[selected]}
      onSelectionChange={(keys) => {
        const next = items.find((item) => keys.has(item.id));
        if (next) onSelect(next.id);
      }}
      className={cn(
        "border-hairline bg-surface inline-flex h-8 gap-0.5 rounded-md border p-0.5",
        fill && "max-sm:grid max-sm:h-auto max-sm:w-full max-sm:auto-cols-fr max-sm:grid-flow-col",
      )}
    >
      {items.map((item) => (
        <ToggleButtonRoot
          key={item.id}
          id={item.id}
          className={cn(
            "text-ink-muted data-[selected=true]:bg-card data-[selected=true]:text-ink data-[selected=true]:ring-border-strong data-[hovered=true]:text-ink h-full min-w-0 gap-1 rounded-sm bg-transparent px-2.5 font-medium shadow-none data-[selected=true]:ring-1",
            fill && "max-sm:min-h-touch",
          )}
        >
          {item.id === selected && <Check aria-hidden="true" className="size-3.5" />}
          {item.label}
        </ToggleButtonRoot>
      ))}
    </ToggleButtonGroupRoot>
  );
}
