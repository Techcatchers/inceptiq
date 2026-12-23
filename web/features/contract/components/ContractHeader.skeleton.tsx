// The contract's header while it loads: the crumbs, the title, the chips, the signature line and the
// PROTOLAB line. Pure markup.
import { FingerprintChipSkeleton } from "@/ui/fingerprint-chip.skeleton";
import { SignatureLineSkeleton } from "@/ui/signature-line.skeleton";
import { Skeleton } from "@/ui/skeleton";

export function ContractHeaderSkeleton() {
  return (
    <div aria-hidden="true" className="grid gap-2">
      <Skeleton className="h-3 w-40 rounded-sm" />
      <Skeleton className="h-6 w-64 rounded-sm" />
      <div className="flex gap-2">
        <FingerprintChipSkeleton />
        <Skeleton className="h-6 w-48 rounded-full" />
      </div>
      <Skeleton className="h-3 w-3/5 rounded-sm" />
      <SignatureLineSkeleton />
      <Skeleton className="h-4 w-4/5 rounded-sm" />
    </div>
  );
}
