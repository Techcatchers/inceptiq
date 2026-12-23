// Used in (ADR 0017 §2, UsedIn): the contract versions whose systems touch the entry, and the requests
// whose exploration chose it. Read-only; drawn only when there's one.
import { contractHref } from "@/features/contract/helpers";
import { RowList, RowListItem } from "@/ui/row-list";
import { TextLink } from "@/ui/link";
import type { KbEntry } from "../schemas";

export function UsedInCard({ used }: { used: KbEntry["used_in"] }) {
  if (used.contracts.length + used.explorations.length === 0) return null;
  return (
    <RowList title="Used in" headingId="kb-used-in">
      {used.contracts.map((c) => (
        <RowListItem key={`${c.cr}-${String(c.version)}`}>
          <TextLink
            href={contractHref(c.cr)}
            stretched
            className="text-ink hover:text-ink font-medium no-underline"
          >
            {c.cr} · contract v{c.version}
          </TextLink>
          <p className="text-meta text-ink-muted">
            {c.system} · {c.status.replaceAll("_", " ")}
          </p>
        </RowListItem>
      ))}
      {used.explorations.map((e) => (
        <RowListItem key={`x-${e.cr}`}>
          <TextLink
            href={`/requests/?cr=${encodeURIComponent(e.cr)}&tab=impact`}
            stretched
            className="text-ink hover:text-ink font-medium no-underline"
          >
            {e.title}
          </TextLink>
          <p className="text-meta text-ink-muted">{e.cr} · its exploration chose this entry</p>
        </RowListItem>
      ))}
    </RowList>
  );
}
