"use client";

// The question card's options (DESIGN.md question-option): rows at least 2.75rem high on HeroUI's
// RadioGroup (React Aria's: arrow keys move, Space selects). Each row holds its text and, under it, its
// consequence. The selected row sits on the accent tint with an accent outline and the radio checked,
// so the choice isn't colour alone.
import {
  Label,
  RadioContent,
  RadioControl,
  RadioGroupRoot,
  RadioIndicator,
  RadioRoot,
} from "@heroui/react";
import type { ReactNode } from "react";

export function OptionGroup({
  label,
  value,
  onChange,
  children,
  disabled,
}: {
  /** The question, as the group's accessible name. */
  label: string;
  value: string | null;
  onChange: (value: string) => void;
  children: ReactNode;
  disabled?: boolean;
}) {
  return (
    <RadioGroupRoot
      aria-label={label}
      value={value}
      onChange={onChange}
      isDisabled={disabled}
      className="grid gap-2"
    >
      {children}
    </RadioGroupRoot>
  );
}

export function OptionRow({
  value,
  title,
  detail,
}: {
  value: string;
  title: ReactNode;
  detail?: ReactNode;
}) {
  return (
    <RadioRoot
      value={value}
      className="border-hairline bg-card min-h-touch data-[selected=true]:border-accent data-[selected=true]:bg-accent-tint mt-0 rounded-md border data-[selected=true]:outline data-[selected=true]:outline-1 data-[selected=true]:outline-[var(--accent)]"
    >
      <RadioContent className="flex w-full cursor-pointer items-start gap-3 px-4 py-3 text-left">
        <RadioControl className="mt-0.5 shrink-0">
          <RadioIndicator />
        </RadioControl>
        <span className="grid gap-0.5">
          <Label className="text-body text-ink cursor-pointer font-medium">{title}</Label>
          {detail && <span className="text-body text-ink-muted">{detail}</span>}
        </span>
      </RadioContent>
    </RadioRoot>
  );
}
