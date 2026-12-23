"use client";

// HeroUI's Switch (React Aria's) in INCEPTIQ's house style: a
// 2rem by 1.125rem track, the card tone with a border-strong ring when off and the accent when on; the knob
// ink-subtle when off and the card tone when on. When on, a check shows beside the label, so "on" is never
// colour alone. The label is meta at 500. The knob's slide stops under reduced motion.
// <Switch isSelected={on} onChange={setOn} srSuffix=" for Finance">Signs off</Switch>
import { SwitchContent, SwitchControl, SwitchRoot, SwitchThumb } from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { Check } from "./icons";

export function Switch({
  isSelected,
  onChange,
  children,
  srSuffix,
  isReadOnly,
  className,
}: {
  isSelected: boolean;
  onChange: (on: boolean) => void;
  /** The visible label; the accessible name starts with it. */
  children: ReactNode;
  /** Read only to screen readers after the label: " for Finance". */
  srSuffix?: string;
  isReadOnly?: boolean;
  className?: string;
}) {
  return (
    <SwitchRoot
      isSelected={isSelected}
      onChange={onChange}
      isReadOnly={isReadOnly}
      className={cn("group/switch gap-0", className)}
    >
      <SwitchContent
        className={cn(
          "inline-flex min-h-8 cursor-pointer items-center gap-2 rounded-md",
          "data-[focus-visible=true]:outline-accent outline-none data-[focus-visible=true]:outline-2 data-[focus-visible=true]:outline-offset-2",
        )}
      >
        <SwitchControl
          className={cn(
            "border-border-strong bg-card h-4.5 w-8 shrink-0 rounded-full border shadow-none",
            "group-data-[selected=true]/switch:border-accent group-data-[selected=true]/switch:bg-accent",
          )}
        >
          <SwitchThumb
            className={cn(
              "bg-ink-subtle size-3 rounded-full shadow-none [--switch-thumb-offset:0.875rem] motion-reduce:transition-none",
              "group-data-[selected=true]/switch:bg-card",
            )}
          />
        </SwitchControl>
        <span className="text-meta text-ink font-medium">
          {children}
          {srSuffix && (
            <>
              {" "}
              <span className="sr-only">{srSuffix.trim()}</span>
            </>
          )}
        </span>
        <Check
          aria-hidden="true"
          className="text-ink-muted invisible size-3.5 group-data-[selected=true]/switch:visible"
        />
      </SwitchContent>
    </SwitchRoot>
  );
}
