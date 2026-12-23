// A role chip while it loads: a chip-high tag. Pure markup.
import { Skeleton } from "./skeleton";

export function RoleChipSkeleton() {
  return <Skeleton aria-hidden="true" className="h-5 w-24 rounded-sm" />;
}
