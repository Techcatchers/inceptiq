import type { Metadata } from "next";
import { Suspense } from "react";
import { CrPage } from "@/features/requests/components/CrPage";
import { CrPageSkeleton } from "@/features/requests/components/CrPage.skeleton";

export const metadata: Metadata = { title: "Requests · INCEPTIQ" };

// /requests/?cr=CR-1042&tab=foryou: useSearchParams needs a Suspense boundary in a static export.
export default function Requests() {
  return (
    <Suspense fallback={<CrPageSkeleton />}>
      <CrPage />
    </Suspense>
  );
}
