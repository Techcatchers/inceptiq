// HeroUI's text field parts with INCEPTIQ's house style: a 2.25rem field with a border-strong edge (from
// tokens.css) and no field shadow. HeroUI's own sizes and colours already come from the tokens (label
// text-sm in --foreground, help text-xs in --muted, errors in --danger), so only what differs is passed:
// HeroUI merges a slot's className with its default theme, which drops a size next to a colour.
// Compose them:
// <TextField value={v} onChange={setV}><Label>Username</Label><Input /></TextField>
import {
  Description as HeroDescription,
  FieldError as HeroFieldError,
  Input as HeroInput,
  Label as HeroLabel,
} from "@heroui/react";
import type { ComponentProps, JSXElementConstructor } from "react";
import { cn } from "./cn";

export { TextField } from "@heroui/react";

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- ComponentProps' own constraint
type WithClass<T extends JSXElementConstructor<any>> = Omit<ComponentProps<T>, "className"> & {
  className?: string;
};

export function Input({
  className,
  mono,
  ...props
}: WithClass<typeof HeroInput> & { mono?: boolean }) {
  return (
    <HeroInput
      className={cn(
        // HeroUI keeps 1rem below 40rem, so iOS doesn't zoom on focus, and 0.875rem above.
        "h-9 rounded-md shadow-none",
        mono && "font-mono",
        className,
      )}
      {...props}
    />
  );
}

export function Label({ className, ...props }: WithClass<typeof HeroLabel>) {
  // HeroUI marks required fields with a red asterisk; red is reserved for state (DESIGN.md), and the
  // approved forms don't show one, so it's hidden. Required fields still say so (aria-required).
  return <HeroLabel className={cn("after:hidden", className)} {...props} />;
}

export function Description({ className, ...props }: WithClass<typeof HeroDescription>) {
  return <HeroDescription className={className} {...props} />;
}

export function FieldError({ className, ...props }: WithClass<typeof HeroFieldError>) {
  return <HeroFieldError className={cn("px-0", className)} {...props} />;
}
