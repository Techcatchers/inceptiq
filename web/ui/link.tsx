// HeroUI's Link as INCEPTIQ's text link: accent, a 1px underline offset 0.2em, deep accent on hover.
// Internal hrefs go through the router (ui/providers.tsx).
import { LinkRoot } from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { ExternalLink } from "./icons";

// `static`: HeroUI's link is `relative`, which would keep the ::after on the text; its focus ring
// (a ring and its offset, both box-shadows) moves to the ::after's outline, round the row.
const STRETCHED =
  "static after:absolute after:inset-0 after:rounded-md data-[focus-visible]:ring-0 data-[focus-visible]:ring-offset-0 data-[focus-visible]:after:outline-accent data-[focus-visible]:after:outline-2 data-[focus-visible]:after:-outline-offset-2";

export function TextLink({
  href,
  children,
  muted,
  className,
  onPress,
  external,
  label,
  describedBy,
  stretched,
}: {
  href: string;
  children: ReactNode;
  /** Ink-muted, for breadcrumbs. */
  muted?: boolean;
  className?: string;
  onPress?: () => void;
  /** Opens in a new tab (noopener), with the external icon. */
  external?: boolean;
  /** The accessible name, when the visible text doesn't name the target. */
  label?: string;
  /** Ids of the text that describes the link (a row's status and risk). */
  describedBy?: string;
  /** Covers its nearest positioned ancestor (a row), with the focus ring drawn round that, as
   * `StretchedButton` does. */
  stretched?: boolean;
}) {
  return (
    <LinkRoot
      href={href}
      onPress={onPress}
      aria-label={label}
      aria-describedby={describedBy}
      {...(external && { target: "_blank", rel: "noopener noreferrer" })}
      className={cn(
        "text-accent hover:text-accent-strong inline rounded-sm font-normal underline decoration-1 underline-offset-[0.2em]",
        muted && "text-ink-muted hover:text-ink",
        stretched && STRETCHED,
        className,
      )}
    >
      {children}
      {external && (
        <ExternalLink aria-hidden="true" className="ml-0.5 inline size-3 align-baseline" />
      )}
    </LinkRoot>
  );
}
