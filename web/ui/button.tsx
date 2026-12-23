"use client";

// HeroUI's Button with INCEPTIQ's house style (DESIGN.md button-primary / button-secondary / ghost):
// HeroUI renders its own classes, and these utilities override them. Brand it here, never at call
// sites. ButtonLink is the same look on a link (React Aria's, so internal hrefs use the router).
import { Button as HeroButton, buttonVariants, type ButtonProps } from "@heroui/react";
import { Link as AriaLink, type LinkProps } from "react-aria-components";
import { cn, tv } from "./cn";
import type { LucideIcon } from "./icons";

const SOLID_HIGHLIGHT = "shadow-[inset_0_1px_0_rgb(255_255_255/0.18)]";

const house = tv({
  base: [
    // The size is HeroUI's text-sm (0.875rem, the mock's): a size class here would be dropped by
    // HeroUI's merge next to each variant's colour.
    "h-9 gap-2 rounded-md px-3.5 font-semibold tracking-tight [&_svg]:size-4",
    // Disabled reads as unavailable, not as a faded accent (the approved mock).
    "data-[disabled=true]:bg-surface-muted data-[disabled=true]:text-ink-subtle data-[disabled=true]:border-hairline data-[disabled=true]:opacity-100 data-[disabled=true]:shadow-none",
    // Pending looks the same: unavailable while it works, never a faded accent with a
    // low-contrast label.
    "data-[pending=true]:bg-surface-muted data-[pending=true]:text-ink-subtle data-[pending=true]:border-hairline data-[pending=true]:opacity-100 data-[pending=true]:shadow-none",
  ],
  variants: {
    variant: {
      primary: `bg-accent text-card data-[hovered=true]:bg-accent-strong ${SOLID_HIGHLIGHT}`,
      secondary:
        "border-border-strong bg-card text-ink data-[hovered=true]:bg-surface-muted border",
      tertiary: "",
      outline: "border-hairline border",
      ghost:
        "text-ink-muted data-[hovered=true]:bg-surface-muted data-[hovered=true]:text-ink px-2 font-medium data-[disabled=true]:border-transparent data-[disabled=true]:bg-transparent",
      danger: SOLID_HIGHLIGHT,
      "danger-soft": "",
    },
  },
});

// Text in running type that opens something (Home's project name in its headline): the surrounding
// size and weight in ink, a dotted border-strong underline, and surface-muted with a solid underline on
// hover and while open. Displayed inline, so a long name wraps inside it; no press scale. Utilities
// beat HeroUI's own button classes (a lower layer), so this replaces the house base, not adds to it.
const INLINE = [
  "text-ink inline h-auto min-w-0 gap-0 rounded-sm px-0.5 whitespace-normal",
  "[font-size:inherit] [font-weight:inherit] [line-height:inherit] [letter-spacing:inherit] [text-align:inherit]",
  "decoration-border-strong underline decoration-dotted decoration-[length:0.125rem] underline-offset-[0.22em]",
  "data-[hovered=true]:bg-surface-muted data-[hovered=true]:decoration-ink-muted data-[hovered=true]:decoration-solid",
  "aria-expanded:bg-surface-muted aria-expanded:decoration-ink-muted aria-expanded:decoration-solid",
  "transition-[background-color,text-decoration-color] duration-150 ease-out data-[pressed=true]:transform-none",
].join(" ");

type Variant = "primary" | "secondary" | "ghost";
type Props = Omit<ButtonProps, "className"> & { className?: string };

export function Button({
  className,
  variant,
  ...props
}: Omit<Props, "variant"> & { variant?: ButtonProps["variant"] | "inline" }) {
  if (variant === "inline") {
    return <HeroButton variant="ghost" className={cn(INLINE, className)} {...props} />;
  }
  return <HeroButton variant={variant} className={house({ variant, className })} {...props} />;
}

/** A small icon-only ghost button (remove from a chip, close). `label` is its accessible name. */
export function IconButton({
  label,
  icon: Icon,
  onPress,
  autoFocus,
}: {
  label: string;
  icon: LucideIcon;
  onPress: () => void;
  /** Focused on mount (a popover's Close). */
  autoFocus?: boolean;
}) {
  return (
    <HeroButton
      isIconOnly
      autoFocus={autoFocus}
      variant="ghost"
      aria-label={label}
      onPress={onPress}
      className="text-ink-subtle data-[hovered=true]:bg-surface-muted data-[hovered=true]:text-ink size-6 min-w-0 rounded-sm p-0 [&_svg]:size-3.5"
    >
      <Icon aria-hidden="true" />
    </HeroButton>
  );
}

/** An accent text action that sits in running text ("Show all"): a button, never a link. */
export function TextButton({ className, ...props }: Props) {
  return (
    <HeroButton
      variant="ghost"
      className={cn(
        "text-accent data-[hovered=true]:text-accent-strong h-auto min-w-0 justify-self-start rounded-sm p-0 font-medium data-[hovered=true]:bg-transparent",
        className,
      )}
      {...props}
    />
  );
}

type LinkButtonProps = Omit<LinkProps, "className"> & { className?: string; variant: Variant };

/** A link that looks like a button: for navigation (internal or `target="_blank"`), never for actions. */
export function ButtonLink({ className, variant, ...props }: LinkButtonProps) {
  return (
    <AriaLink
      className={house({
        variant,
        className: [buttonVariants({ variant }), "no-underline", className],
      })}
      {...props}
    />
  );
}
