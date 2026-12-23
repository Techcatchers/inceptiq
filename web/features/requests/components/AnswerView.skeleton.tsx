// The answer view while it loads (approved states: the question card's blocks). Pure markup.
import { Skeleton } from "@/ui/skeleton";

const OPTIONS = ["a", "b", "c"];

export function AnswerViewSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <Skeleton className="h-4 w-20 rounded-sm" />
      <Skeleton className="h-16 rounded-md" />
      <div className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
        <Skeleton className="h-4 w-1/2 rounded-sm" />
        <Skeleton className="h-12 w-4/5 rounded-sm" />
        {OPTIONS.map((key) => (
          <Skeleton key={key} className="h-14 rounded-md" />
        ))}
        <Skeleton className="h-11 rounded-md" />
      </div>
    </div>
  );
}
