// A status strip (approved Connection screen): one ledger row of label and value, in a card, with a
// meta sub-line. Four across, two below 55rem, one below 40rem. No big numbers: this is not a metric
// template.
import type { ReactNode } from "react";
import { Card } from "./card";

export interface StripItem {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
}

export function StatusStrip({ items }: { items: StripItem[] }) {
  return (
    <Card className="overflow-hidden">
      <dl className="tablet:grid-cols-4 grid grid-cols-1 sm:grid-cols-2">
        {items.map((item) => (
          <div
            key={item.label}
            className="border-hairline -mt-px -ml-px grid min-w-0 content-start gap-1 border-t border-l px-4 py-3"
          >
            <dt className="text-meta text-ink-muted">{item.label}</dt>
            <dd className="flex flex-wrap items-center gap-x-1 font-medium">
              {item.value}
              {item.sub && (
                <span className="text-meta text-ink-muted font-normal">
                  <span aria-hidden="true">· </span>
                  {item.sub}
                </span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
