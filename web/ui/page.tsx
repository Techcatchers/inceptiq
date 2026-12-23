// A page inside the app frame: centred, padded, cards 1.5rem apart (the card system), and its header:
// an optional breadcrumb, the headline (the page's h1), the project line on project-scoped pages, a
// meta line and actions on the right.
import type { ReactNode, Ref } from "react";
import { cn } from "./cn";
import { Folder } from "./icons";
import { TextLink } from "./link";

const WIDTHS = {
  thread: "max-w-thread",
  form: "max-w-form",
  flow: "max-w-flow",
  // The CR measure plus the page's padding, so the column inside is 52rem, as on the CR page.
  cr: "max-w-[calc(var(--container-cr)+--spacing(12))]",
  wide: "max-w-shell",
  // A data tab (Simulate, Change, the Contract's data tabs): 72rem of content, the shell inset by
  // space-16 each side, plus the page's padding.
  data: "max-w-[calc(var(--container-shell)-2*--spacing(16)+--spacing(12))]",
};

/** A page width's class, for a frame that isn't a `Page` (the CR and Contract pages' bands). */
export const pageWidth = (width: keyof typeof WIDTHS) => WIDTHS[width];

/** The CR measure (52rem), centred, for content inside a wider frame: a data tab's page banners and
 * its empty or failed states keep the header's width and axis. */
export const MEASURE = "mx-auto w-full max-w-cr";

export function Page({
  width,
  children,
  busy,
  className,
}: {
  width: keyof typeof WIDTHS;
  children: ReactNode;
  /** While a skeleton stands in for the content (PRD 12 §2). */
  busy?: boolean;
  className?: string;
}) {
  return (
    <div
      aria-busy={busy || undefined}
      className={cn(
        "gap-card-gap mx-auto grid w-full px-4 pt-6 pb-12 sm:px-6 sm:pt-8",
        WIDTHS[width],
        className,
      )}
    >
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  crumbs,
  meta,
  actions,
  titleRef,
  project,
}: {
  title: ReactNode;
  crumbs?: ReactNode;
  /** The project a project-scoped page shows, with "Change on Home":
   * the project is chosen on Home only. */
  project?: { name: string } | null;
  meta?: ReactNode;
  actions?: ReactNode;
  /** For moving focus to the h1 by script, when what had focus goes away. Not a tab stop, no ring. */
  titleRef?: Ref<HTMLHeadingElement>;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="grid max-w-[64ch] gap-1">
        {crumbs && (
          <nav
            aria-label="Breadcrumb"
            className="text-meta text-ink-muted flex flex-wrap items-center gap-1"
          >
            {crumbs}
          </nav>
        )}
        <h1
          ref={titleRef}
          tabIndex={titleRef ? -1 : undefined}
          className="text-headline font-semibold outline-none"
        >
          {title}
        </h1>
        {project && (
          <p className="text-meta text-ink-muted flex flex-wrap items-center gap-x-2 gap-y-1">
            <Folder aria-hidden="true" className="text-ink-subtle size-3.5 shrink-0" />
            <span className="text-ink min-w-0 font-medium break-words">
              <span className="sr-only">Project: </span>
              {project.name}
            </span>
            <span aria-hidden="true">·</span>
            <TextLink href="/?choose=project">Change on Home</TextLink>
          </p>
        )}
        {meta && <div className="text-meta text-ink-muted">{meta}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
