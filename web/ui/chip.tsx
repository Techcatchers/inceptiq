"use client";

// HeroUI's Chip with INCEPTIQ's house style (DESIGN.md status-chip): a neutral pill in meta type
// (HeroUI's text-xs), with tabular figures so timestamps line up. Coloured chips keep HeroUI's soft
// variants. Never add a size class here: HeroUI's merge would drop it next to the colour.
import { Chip as HeroChip, type ChipProps } from "@heroui/react";
import { tv } from "./cn";

const house = tv({
  base: "rounded-full px-2 tabular-nums",
  variants: {
    color: {
      default: "bg-surface-muted text-ink-muted",
      accent: "",
      success: "",
      warning: "",
      danger: "",
    },
  },
  defaultVariants: { color: "default" },
});

type Props = Omit<ChipProps, "className"> & { className?: string };

export function Chip({ className, color = "default", ...props }: Props) {
  return <HeroChip color={color} className={house({ color, className })} {...props} />;
}
