"use client";

// A button stretched over its row (DESIGN.md, Home suggestions: the suggestion row). Its ::after
// covers the nearest positioned ancestor, so the whole row presses, and the focus ring is drawn on that
// ::after, inset by the ring's width, so it outlines the row. Controls that must stay pressable on the
// row sit above it (`relative z-1`). React Aria's Button, unstyled: HeroUI's button draws its own box,
// position and press scale, which a stretched control mustn't have.
import { Button as AriaButton, type ButtonProps } from "react-aria-components";
import { cn } from "./cn";

type Props = Omit<ButtonProps, "className"> & { className?: string };

export function StretchedButton({ className, ...props }: Props) {
  return (
    <AriaButton
      className={cn(
        "min-w-0 cursor-pointer text-left outline-none after:absolute after:inset-0 after:rounded-md",
        "data-[focus-visible]:after:outline-accent data-[focus-visible]:after:outline-2 data-[focus-visible]:after:-outline-offset-2",
        className,
      )}
      {...props}
    />
  );
}
