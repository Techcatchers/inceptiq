// The provenance badge while it loads: a chip-high pill. Pure markup.
import { Skeleton } from "./skeleton";

export function ProvenanceBadgeSkeleton() {
  return <Skeleton aria-hidden="true" className="h-5 w-24 rounded-full" />;
}
