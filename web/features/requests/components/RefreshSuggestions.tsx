"use client";

// The suggestions' ghost Refresh (or "Try again"), for admins and editors. While a run is preparing it
// reads "Refreshing…" and its icon turns (motion-safe only); it stays focusable, marked aria-disabled.
// Its label, not its padding, ends on the section's content edge.
import { Button } from "@/ui/button";
import { cn } from "@/ui/cn";
import { RefreshCw } from "@/ui/icons";

export function RefreshSuggestions({
  label,
  busy,
  onPress,
}: {
  label: string;
  busy: boolean;
  onPress: () => void;
}) {
  return (
    <Button
      variant="ghost"
      aria-disabled={busy || undefined}
      onPress={() => {
        if (!busy) onPress();
      }}
      className="aria-disabled:text-ink-subtle -mr-2 aria-disabled:cursor-not-allowed aria-disabled:bg-transparent"
    >
      <RefreshCw aria-hidden="true" className={cn(busy && "motion-safe:animate-spin")} />
      {busy ? "Refreshing…" : label}
    </Button>
  );
}
