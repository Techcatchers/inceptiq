// HeroUI's Card with INCEPTIQ's card system (the app-screens design):
// a card-toned card on the paper page, radius lg, Raised at rest (its ring is the edge; 19 Nov 2026). The
// header, body and footer carry the padding. `focus` is the one focal card per view (Lifted with the
// border-strong ring, headline title); `muted` is a placeholder (dashed, no fill, no shadow: the
// store's roadmap tiles).
// Never nest cards. Pass layout classes only: HeroUI merges className again with its default theme.
import {
  CardContent,
  CardFooter as HeroCardFooter,
  CardHeader as HeroCardHeader,
  CardRoot,
  type CardProps,
} from "@heroui/react";
import type { ComponentProps, ReactNode } from "react";
import { cn } from "./cn";

// Elevation by layer: the card's edge is its shadow's 1px ring, never a border.
// `border-0`: HeroUI's transparent card sets a border style. Only the muted placeholder keeps one.
const VARIANTS = {
  default: "border-0 bg-card shadow-raised",
  focus: "border-0 bg-card shadow-lifted-strong",
  muted: "border border-border-strong border-dashed bg-transparent shadow-none",
};

type Props = Omit<CardProps, "className" | "variant"> & {
  className?: string;
  variant?: keyof typeof VARIANTS;
  /** A card that takes focus after an action: its id, and tabIndex -1. */
  id?: string;
  tabIndex?: number;
};

export function Card({ className, variant = "default", ...props }: Props) {
  return (
    <CardRoot
      variant="transparent"
      data-variant={variant}
      className={cn(
        "text-ink group/card min-w-0 gap-0 rounded-lg p-0",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}

export function CardHeader({ className, ...props }: ComponentProps<typeof HeroCardHeader>) {
  return (
    <HeroCardHeader
      className={cn(
        "px-card-x pt-card-y flex min-w-0 flex-row flex-wrap items-center gap-x-3 gap-y-2",
        className,
      )}
      {...props}
    />
  );
}

/** The card title: title size, or headline size on the focus card. A real heading, so pick its level. */
export function CardTitle({
  as: Heading = "h2",
  className,
  children,
  id,
  tabIndex,
}: {
  as?: "h2" | "h3" | "h4";
  className?: string;
  children: ReactNode;
  id?: string;
  /** -1 for a heading focus moves to after an action. Not a tab stop; no ring. */
  tabIndex?: number;
}) {
  return (
    <Heading
      id={id}
      tabIndex={tabIndex}
      className={cn(
        "text-title group-data-[variant=focus]/card:text-headline min-w-0 font-semibold outline-none",
        className,
      )}
    >
      {children}
    </Heading>
  );
}

export function CardBody({ className, ...props }: ComponentProps<typeof CardContent>) {
  return (
    <CardContent
      className={cn("px-card-x pb-card-y grid min-w-0 gap-3 pt-3", className)}
      {...props}
    />
  );
}

export function CardFooter({ className, ...props }: ComponentProps<typeof HeroCardFooter>) {
  return (
    <HeroCardFooter
      className={cn(
        "border-hairline px-card-x flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t py-3",
        className,
      )}
      {...props}
    />
  );
}
