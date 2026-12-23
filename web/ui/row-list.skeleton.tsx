// RowList while it loads (PRD 12 §2, Skeletons): the same card, header padding and ruled rows, two
// bars a row (the text, then its meta line), with a trailing pill where rows carry chips. Pure markup.
import { Card } from "./card";
import { Skeleton } from "./skeleton";

const WIDTHS = [
  { key: "a", text: "w-4/5", line: "w-1/3" },
  { key: "b", text: "w-2/3", line: "w-1/2" },
  { key: "c", text: "w-3/4", line: "w-2/5" },
];

/** Placeholder rows inside a real RowList (its header is already drawn). */
export function RowListItemsSkeleton({ trailing }: { trailing?: boolean }) {
  return WIDTHS.map((row) => (
    <li
      key={row.key}
      aria-hidden="true"
      className="px-card-x grid gap-2 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-x-4"
    >
      <span className="grid gap-2">
        <Skeleton className={`h-4 rounded-sm ${row.text}`} />
        <Skeleton className={`h-3 rounded-sm ${row.line}`} />
      </span>
      {trailing && <Skeleton className="h-5 w-32 rounded-full" />}
    </li>
  ));
}

/** The whole list: the card, a title bar, then the rows. */
export function RowListSkeleton({ trailing }: { trailing?: boolean }) {
  return (
    <Card aria-hidden="true">
      <div className="px-card-x py-card-y flex min-h-8 items-center">
        <Skeleton className="h-5 w-24 rounded-sm" />
      </div>
      <ul className="border-hairline divide-hairline divide-y border-t">
        <RowListItemsSkeleton trailing={trailing} />
      </ul>
    </Card>
  );
}
