// A summary row on the Sources tab's "From requests": what came from the project's requests (its
// decisions, its signed contracts), with the count on the right; the row opens that tab.
import { formatCount } from "@/lib/numbers";
import type { LucideIcon } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { RowListItem } from "@/ui/row-list";

export function RequestsSummaryRow({
  href,
  icon: Icon,
  title,
  line,
  n,
}: {
  href: string;
  icon: LucideIcon;
  title: string;
  line: string;
  n: number;
}) {
  return (
    <RowListItem>
      <div className="grid grid-cols-[1.25rem_minmax(0,1fr)_auto] gap-x-3 gap-y-0.5">
        <Icon aria-hidden="true" className="text-ink-muted mt-0.5 size-4" />
        <TextLink
          href={href}
          stretched
          className="text-ink hover:text-ink font-medium no-underline"
        >
          {title}
        </TextLink>
        <span className="text-meta text-ink-muted text-right tabular-nums">{formatCount(n)}</span>
        <p className="text-meta text-ink-muted col-[2/-1]">{line}</p>
      </div>
    </RowListItem>
  );
}
