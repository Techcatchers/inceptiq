import { Suspense } from "react";
import { HomePage } from "@/features/requests/components/HomePage";
import { HomePageSkeleton } from "@/features/requests/components/HomePage.skeleton";

// Home (approved screen 4): the project, the composer and Recent. Everything on it is the signed-in
// user's, so it loads in the browser (PRD 12 §5). It reads `?choose=project`, and useSearchParams
// needs a Suspense boundary in a static export.
export default function Home() {
  return (
    <Suspense fallback={<HomePageSkeleton />}>
      <HomePage />
    </Suspense>
  );
}
