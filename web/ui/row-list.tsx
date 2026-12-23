// A titled list in a card (Home's Recent and suggestions share one list): a
// section named by its heading, then the card's header (the title, meta and actions on the right, an
// optional line, and a quiet note with an info icon, or a motion-safe spinner while preparing), then
// one hairline-ruled list running edge to edge (or groups of them, each under its band; ui/row-group),
// so every list's text sits on the card's padding. Requests' lists take the column label strip
// (`strip`) in place of that header: the polite status at the left, then each fixed column's label on
// the rows' own tracks, hidden from screen readers; the title is a visually hidden h2.
// A row is either a link or a stretched button over the row, so the whole row takes the hover.
import type { ComponentProps, ReactNode } from "react";
import { Card, CardTitle } from "./card";
import { cn } from "./cn";
import { Info, LoaderCircle } from "./icons";

/** The list under the header: one `ul`, or the groups. The last row keeps the card's corners,
 * unless a footer comes after it. */
function rowsOf({
  groups,
  footer,
  children,
}: {
  groups: ReactNode;
  footer: boolean;
  children: ReactNode;
}) {
  if (groups)
    return (
      <div
        className={cn(
          "border-hairline border-t",
          !footer && "[&>:last-child_li:last-child]:rounded-b-lg",
        )}
      >
        {groups}
      </div>
    );
  return (
    <ul
      className={cn(
        "border-hairline divide-hairline divide-y border-t empty:hidden",
        !footer && "[&>li:last-child]:rounded-b-lg",
      )}
    >
      {children}
    </ul>
  );
}

type Strip = { status: ReactNode; actions?: ReactNode; columns: ReactNode; grid: string };
type Note = { text: string; preparing?: boolean } | null;

/** Requests' header: the title hidden, then the polite status and the column labels on the rows'
 * tracks, the labels hidden from screen readers. */
function StripHeader({ strip, title, id }: { strip: Strip; title: ReactNode; id: string }) {
  return (
    <>
      <h2 id={id} tabIndex={-1} className="sr-only">
        {title}
      </h2>
      <div className={cn("px-card-x grid min-h-12 items-baseline py-3", strip.grid)}>
        {/* The actions (Clear filters) sit beside the polite region, never inside it. */}
        <div className="text-meta text-ink-muted flex min-w-0 flex-wrap items-baseline gap-x-2">
          <p role="status">{strip.status}</p>
          {strip.actions}
        </div>
        <div aria-hidden="true" className="contents">
          {strip.columns}
        </div>
      </div>
    </>
  );
}

/** The title, meta and actions, an optional line, then the note. */
function Header({
  title,
  id,
  meta,
  line,
  note,
}: {
  title: ReactNode;
  id: string;
  meta?: ReactNode;
  line?: ReactNode;
  note?: Note;
}) {
  const Icon = note?.preparing ? LoaderCircle : Info;
  return (
    <div className="px-card-x py-card-y grid gap-3">
      <div className="grid gap-1">
        <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <CardTitle id={id} tabIndex={-1} className="text-balance">
            {title}
          </CardTitle>
          {meta && (
            <div className="text-meta text-ink-muted ml-auto flex items-center gap-2">{meta}</div>
          )}
        </div>
        {line}
      </div>
      <p hidden={!note} className="text-meta text-ink-muted flex items-start gap-2 leading-snug">
        {note && (
          <>
            <Icon
              aria-hidden="true"
              // Nudged 1px down onto the first line's cap height.
              className={cn(
                "text-ink-subtle mt-[0.0625rem] size-3.5 shrink-0",
                note.preparing && "motion-safe:animate-spin",
              )}
            />
            <span>{note.text}</span>
          </>
        )}
      </p>
    </div>
  );
}

export function RowList({
  title,
  headingId,
  meta,
  line,
  note,
  busy,
  status,
  groups,
  footer,
  strip,
  empty,
  children,
}: {
  title: ReactNode;
  /** The heading's id: it names the section, and focus can move to it (tabIndex -1). */
  headingId: string;
  /** The header's right side: meta text and actions. */
  meta?: ReactNode;
  /** One line under the title. */
  line?: ReactNode;
  /** One quiet meta line; `preparing` swaps the info icon for a spinner. Announce it elsewhere. */
  note?: Note;
  busy?: boolean;
  /** A polite live region's text, inside the section. Absent: no live region. */
  status?: string;
  /** In place of the one list: `RowGroup`s, each with its heading band (Recent's Needs you and In
   * progress). The last group's last row keeps the card's corners. */
  groups?: ReactNode;
  /** Under the list, on a hairline: Show more. */
  footer?: ReactNode;
  /** In place of the header: the title hidden, the polite `status` (so leave RowList's `status`
   * out) and its `actions` beside it, and the `columns`' labels; `grid` is the rows' own tracks. */
  strip?: Strip;
  /** In place of the rows, under a hairline: why there are none, and what to do. */
  empty?: ReactNode;
  /** The rows: `RowListItem`s. With none, the list isn't drawn. */
  children?: ReactNode;
}) {
  return (
    <section aria-labelledby={headingId} aria-busy={busy}>
      <Card>
        {strip ? (
          <StripHeader strip={strip} title={title} id={headingId} />
        ) : (
          <Header title={title} id={headingId} meta={meta} line={line} note={note} />
        )}
        {/* `empty:hidden`: no rows, no rule under the header. The last row keeps the card's corners. */}
        {empty ? (
          <div className="border-hairline px-card-x grid justify-items-start gap-2 border-t py-10">
            {empty}
          </div>
        ) : (
          rowsOf({ groups, footer: Boolean(footer), children })
        )}
        {footer && <div className="border-hairline px-card-x border-t py-2">{footer}</div>}
        {status !== undefined && (
          <p role="status" className="sr-only">
            {status}
          </p>
        )}
      </Card>
    </section>
  );
}

/** One row: the card's side padding, so text edges line up across lists; surface on hover. Its
 * link or stretched button covers it (`relative`); controls above that take `relative z-1`. */
export function RowListItem({
  className,
  still,
  ...props
}: ComponentProps<"li"> & {
  /** A row with nothing to press (a dismissed row's Undo line): no hover. */
  still?: boolean;
}) {
  return (
    <li
      className={cn(
        "px-card-x relative min-w-0 py-3",
        !still && "hover:bg-surface transition-colors duration-150 ease-out",
        className,
      )}
      {...props}
    />
  );
}
