// The inherited card's tally: code's counts, the exception first ("1 not
// explained" in amber), each an icon plus words; zero counts are dropped.
import { Check, CircleDashed, CircleMinus, PenLine, TriangleAlert } from "@/ui/icons";
import { tallyOf, type Baseline } from "../inherited";

const MARKS = {
  unexplained: { icon: TriangleAlert, tone: "text-warning font-medium" },
  explained: { icon: PenLine, tone: "text-ink font-medium" },
  same: { icon: Check, tone: "text-ink-muted" },
  open: { icon: CircleDashed, tone: "text-ink-muted" },
  left: { icon: CircleMinus, tone: "text-ink-muted" },
};

export function InheritedTally({ baseline: b }: { baseline: Baseline }) {
  return (
    <ul aria-label={`Results against ${b.name}`} className="flex flex-wrap gap-x-4 gap-y-1">
      {tallyOf(b).map((t) => {
        const { icon: Icon, tone } = MARKS[t.kind];
        return (
          <li key={t.kind} className={`text-meta inline-flex items-center gap-1.5 ${tone}`}>
            <Icon aria-hidden="true" className="size-3.5 shrink-0" />
            {t.count} {t.words}
          </li>
        );
      })}
    </ul>
  );
}
