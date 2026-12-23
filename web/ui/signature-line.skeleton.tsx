// The signature line while it loads: three signers' widths on one row. Pure markup.
import { Skeleton } from "./skeleton";

const WIDTHS = ["w-44", "w-48", "w-52"];

export function SignatureLineSkeleton() {
  return (
    <div aria-hidden="true" className="flex flex-wrap gap-x-4 gap-y-1">
      {WIDTHS.map((w) => (
        <Skeleton key={w} className={`h-5 ${w} rounded-sm`} />
      ))}
    </div>
  );
}
