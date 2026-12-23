// A definition list in a card (the decision's focus card, Where it came from, Index checks): the term
// in ink-muted on a fixed 11rem track, the value beside it; under a 34rem card they stack.
import type { ReactNode } from "react";
import { cn } from "@/ui/cn";

export interface Fact {
  term: string;
  value: ReactNode;
}

export function Facts({ facts, className }: { facts: Fact[]; className?: string }) {
  return (
    <div className="@container">
      <dl
        className={cn(
          "grid grid-cols-1 gap-x-6 gap-y-1 @min-[34rem]:grid-cols-[11rem_minmax(0,1fr)] @min-[34rem]:gap-y-2",
          className,
        )}
      >
        {facts.map((f) => (
          <div key={f.term} className="contents">
            <dt className="text-ink-muted pt-1 first:pt-0 @min-[34rem]:pt-0">{f.term}</dt>
            <dd className="min-w-0 break-words">{f.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
