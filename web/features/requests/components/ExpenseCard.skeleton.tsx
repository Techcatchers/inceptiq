// Finance's card while get_cr_expense loads: the title, the intro, the deals and the total line.
import { Skeleton } from "@/ui/skeleton";

const ROWS = ["a", "b", "c", "total"];

export function ExpenseCardSkeleton() {
  return (
    <div aria-hidden="true" className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
      <Skeleton className="h-5 w-2/5 rounded-sm" />
      <Skeleton className="h-4 w-4/5 rounded-sm" />
      {ROWS.map((key) => (
        <Skeleton key={key} className="h-8 rounded-sm" />
      ))}
      <Skeleton className="h-4 w-3/5 rounded-sm" />
    </div>
  );
}
