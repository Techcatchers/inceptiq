// A signed case left out of this simulation (ADR 0015 §4): a surface row, its title and signed ID,
// why it couldn't run, across the figure and result columns, and that it stays named on the contract.
import { CircleMinus } from "@/ui/icons";
import { Td } from "@/ui/table";
import { leftOutWords, wasIn, type LeftOut } from "../inherited";

export function InheritedLeftOutRow({ left }: { left: LeftOut }) {
  const why = leftOutWords(left.reason);
  return (
    <tr className="bg-surface border-hairline border-b last:border-b-0 max-sm:group-data-stack/table:grid max-sm:group-data-stack/table:gap-y-2 max-sm:group-data-stack/table:p-3">
      <Td>
        <span className="block font-medium break-words">{left.title}</span>
        <span className="text-meta text-ink-muted block">
          {wasIn(left.signed_id, left.cr, left.version)}
        </span>
      </Td>
      <Td colSpan={3} label="Why">
        <span className="text-meta text-ink-muted inline-flex items-center gap-1.5">
          <CircleMinus aria-hidden="true" className="size-3.5 shrink-0" />
          Left out
        </span>
        <p className="text-meta text-ink-muted mt-0.5 max-w-[72ch]">
          {why.field ? (
            <>
              The new record has no{" "}
              <code translate="no" className="font-mono">
                {why.field}
              </code>
              , so this case can&apos;t run against the change.
            </>
          ) : (
            why.text
          )}{" "}
          It stays named on the contract.
        </p>
      </Td>
    </tr>
  );
}
