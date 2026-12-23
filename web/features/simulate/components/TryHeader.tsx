// Try your own's card header: its title and "N of 10 kept" (on a k = 3 row; two runs' Try section
// carries both).
import { CardHeader, CardTitle } from "@/ui/card";
import { KEEP_CAP } from "../helpers";

export function TryHeader({ kept }: { kept: number }) {
  return (
    <CardHeader>
      <CardTitle>Try your own record</CardTitle>
      <span className="text-meta text-ink-muted ml-auto">
        {kept} of {KEEP_CAP} kept
      </span>
    </CardHeader>
  );
}
