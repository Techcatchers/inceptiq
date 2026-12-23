// The Timeline while it loads: its card, the totals line and five rows on
// the row's own grid, so nothing moves when the data arrives. Pure markup.
import { Skeleton } from "@/ui/skeleton";
import { TabIntro } from "./TabIntro";

const ROWS = [
  ["a", "w-3/5"],
  ["b", "w-1/2"],
  ["c", "w-2/3"],
  ["d", "w-2/5"],
  ["e", "w-1/2"],
] as const;

export function TimelineSkeleton() {
  return (
    <>
      <TabIntro>Newest first</TabIntro>
      <div aria-hidden="true" className="bg-card shadow-raised @container rounded-lg">
        <div className="px-card-x pt-card-y grid gap-2 pb-3">
          <Skeleton className="h-4 w-16 rounded-sm" />
          <Skeleton className="h-3 w-full max-w-88 rounded-sm" />
        </div>
        <ul className="border-hairline border-t">
          {ROWS.map(([key, width]) => (
            <li
              key={key}
              className="px-card-x border-hairline grid grid-cols-[6.5rem_1.5rem_minmax(0,1fr)_6.5rem] items-center gap-x-3 border-t py-2.5 first:border-t-0 @max-[34rem]:grid-cols-[1.5rem_minmax(0,1fr)_5.25rem]"
            >
              <Skeleton className="h-3 w-18 rounded-sm @max-[34rem]:hidden" />
              <Skeleton className="size-6 rounded-sm" />
              <Skeleton className={`h-3.5 rounded-sm ${width}`} />
              <Skeleton className="h-3 w-14 justify-self-end rounded-sm" />
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
