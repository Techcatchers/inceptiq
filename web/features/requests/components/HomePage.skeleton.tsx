// Home while the project loads (approved states: the composer and chips). Pure markup.
import { Skeleton } from "@/ui/skeleton";

export function HomePageSkeleton() {
  return (
    <div aria-hidden="true" className="bg-canvas min-h-[calc(100dvh-3.25rem)]">
      <div className="max-w-thread mx-auto grid justify-items-center gap-6 px-4 pt-12 pb-16 sm:px-6 sm:pt-16">
        <Skeleton className="h-8 w-3/5 rounded-sm" />
        <Skeleton className="h-30 w-full rounded-lg" />
        <Skeleton className="h-6 w-1/2 rounded-full" />
      </div>
    </div>
  );
}
