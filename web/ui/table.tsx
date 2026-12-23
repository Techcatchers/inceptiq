// A plain semantic table in DESIGN.md's style: meta-styled headers on surface, hairline rows, hover
// on surface, right-aligned tabular figures. Below 40rem it stacks into one block per row, each cell
// labelled from `label` (the mock's pattern), unless `stack={false}`: a short table of a few columns
// (the Knowledge base's kind table) stays a table, its optional columns hidden by `narrow` when the
// table itself is under 34rem (a container query). Native
// markup: no table library is needed for these sizes. The stacking variants key off `data-stack`.
// `TGroup` heads a group of rows with a surface band (Simulate's inherited cases). `dense` sets it in
// meta with tight cells, and `stack="compact"` folds each row under 40rem into wrapping lines, each
// cell labelled only by its own `label` (the Timeline's models): callers order
// and tone the cells with `max-sm:` classes.
import type { ReactNode } from "react";
import { cn } from "./cn";

export function Table({
  caption,
  children,
  className,
  stack = true,
  cols,
  dense,
}: {
  caption: string;
  children: ReactNode;
  className?: string;
  stack?: boolean | "compact";
  dense?: boolean;
  /** Each column's share of the width ("30%"): a fixed layout, so repeated rows share one grid and
   * no cell's content widens its column past the card. */
  cols?: readonly string[];
}) {
  return (
    <div
      data-stack={stack === true || undefined}
      data-compact={stack === "compact" || undefined}
      data-dense={dense || undefined}
      className={cn(
        "group/table overflow-x-auto",
        !stack && "@container/table",
        dense && "text-meta",
        className,
      )}
    >
      {/* The fixed grid holds from 40rem up; under it a stacking table is blocks, not columns. */}
      <table
        className={cn(
          "w-full border-collapse text-left",
          cols && (stack ? "sm:table-fixed" : "table-fixed"),
        )}
      >
        <caption className="sr-only">{caption}</caption>
        {cols && (
          <colgroup className="max-sm:group-data-compact/table:hidden max-sm:group-data-stack/table:hidden">
            {cols.map((width, i) => (
              // Columns are positional.
              <col key={i} style={{ width }} />
            ))}
          </colgroup>
        )}
        {children}
      </table>
    </div>
  );
}

export function THead({ children }: { children: ReactNode }) {
  return (
    <thead className="max-sm:group-data-compact/table:sr-only max-sm:group-data-stack/table:sr-only">
      <tr>{children}</tr>
    </thead>
  );
}

/** `narrow`: hidden in a table under 34rem wide when it doesn't stack (an optional column). */
export function Th({
  children,
  num,
  narrow,
}: {
  children?: ReactNode;
  num?: boolean;
  narrow?: boolean;
}) {
  return (
    <th
      scope="col"
      className={cn(
        "bg-surface text-meta text-ink-muted border-hairline border-b px-3 py-2 align-bottom font-medium whitespace-nowrap",
        "group-data-dense/table:px-2 group-data-dense/table:py-1.5",
        num && "text-right",
        narrow && "@max-[34rem]/table:hidden",
      )}
    >
      {children}
    </th>
  );
}

export function TBody({ children }: { children: ReactNode }) {
  return (
    <tbody className="max-sm:group-data-compact/table:block max-sm:group-data-stack/table:block">
      {children}
    </tbody>
  );
}

/** One group of rows (the row-group band, as `RowGroup`'s): its own body, headed by a surface band
 * with the group's name and count ("Changed, 3" to screen readers), across `span` columns. */
export function TGroup({
  title,
  count,
  span,
  children,
}: {
  title: string;
  count: number;
  span: number;
  children: ReactNode;
}) {
  return (
    <tbody className="max-sm:group-data-stack/table:block">
      <tr className="bg-surface border-hairline border-y max-sm:group-data-stack/table:block">
        <th
          scope="rowgroup"
          colSpan={span}
          aria-label={`${title}, ${String(count)}`}
          className="text-meta text-ink px-3 py-2 text-left font-semibold max-sm:group-data-stack/table:block"
        >
          {title}
          <span className="text-ink-muted ml-1.5 font-normal tabular-nums">{count}</span>
        </th>
      </tr>
      {children}
    </tbody>
  );
}

export function Tr({ children }: { children: ReactNode }) {
  return (
    <tr className="border-hairline hover:bg-surface border-b last:border-b-0 max-sm:group-data-compact/table:flex max-sm:group-data-compact/table:flex-wrap max-sm:group-data-compact/table:gap-x-3 max-sm:group-data-compact/table:gap-y-0.5 max-sm:group-data-compact/table:py-1.5 max-sm:group-data-stack/table:grid max-sm:group-data-stack/table:grid-cols-2 max-sm:group-data-stack/table:gap-x-3 max-sm:group-data-stack/table:gap-y-2 max-sm:group-data-stack/table:p-3">
      {children}
    </tr>
  );
}

/** `label` names the cell when the table stacks; `wide` spans both stacked columns. */
export function Td({
  children,
  label,
  wide,
  num,
  narrow,
  colSpan,
  className,
}: {
  children?: ReactNode;
  label?: string;
  wide?: boolean;
  num?: boolean;
  /** Across this many columns (a left-out row's reason); spans both stacked columns too. */
  colSpan?: number;
  /** Hidden in a table under 34rem wide when it doesn't stack, with its Th. */
  narrow?: boolean;
  className?: string;
}) {
  return (
    <td
      data-label={label}
      colSpan={colSpan}
      className={cn(
        "p-3 align-middle max-sm:group-data-stack/table:block max-sm:group-data-stack/table:p-0",
        "max-sm:group-data-stack/table:before:text-meta max-sm:group-data-stack/table:before:text-ink-muted max-sm:group-data-stack/table:before:mb-0.5 max-sm:group-data-stack/table:before:block max-sm:group-data-stack/table:before:content-[attr(data-label)]",
        "group-data-dense/table:px-2 group-data-dense/table:py-1.5",
        "max-sm:group-data-compact/table:p-0 max-sm:group-data-compact/table:before:mr-1 max-sm:group-data-compact/table:before:content-[attr(data-label)]",
        num &&
          "text-right whitespace-nowrap tabular-nums max-sm:group-data-compact/table:text-left max-sm:group-data-stack/table:text-left",
        (wide || colSpan) && "max-sm:group-data-stack/table:col-span-2",
        narrow && "@max-[34rem]/table:hidden",
        className,
      )}
    >
      {children}
    </td>
  );
}
