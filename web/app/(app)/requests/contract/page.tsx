import type { Metadata } from "next";
import { Suspense } from "react";
import { ContractPage } from "@/features/contract/components/ContractPage";
import { ContractPageSkeleton } from "@/features/contract/components/ContractPage.skeleton";

export const metadata: Metadata = { title: "Contract · INCEPTIQ" };

// /requests/contract/?cr=CR-1061&tab=overview: useSearchParams needs a Suspense boundary in a static
// export.
export default function Contract() {
  return (
    <Suspense fallback={<ContractPageSkeleton />}>
      <ContractPage />
    </Suspense>
  );
}
