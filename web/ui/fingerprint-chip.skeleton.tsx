// The fingerprint chip while it loads. Pure markup.
import { Skeleton } from "./skeleton";

export function FingerprintChipSkeleton() {
  return <Skeleton aria-hidden="true" className="h-6 w-20 rounded-sm" />;
}
