"use client";

// The tab's state in the URL (static export: query params; the design's IMPLEMENTATION.md §1): an
// open system (&code=erp&sandbox=erp&pane=code&run=2), an open Show runs (&scenario=S7), the view
// (&view=evaluation; Combined is the default) and the narrow run filter (&run=2), and how
// the change flows' view and trace (&flow=code&trace=s5). Changed in place on the current path, never a new history entry. A
// tried record is never in the URL; it isn't stored.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { withParams } from "@/features/contract/helpers";

export function useUrlState() {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();
  return {
    params,
    set: (patch: Record<string, string | null>) => {
      router.replace(`${path}?${withParams(params, patch)}`, { scroll: false });
    },
  };
}
