import type { Metadata } from "next";
import { Suspense } from "react";
import { AnswerViewSkeleton } from "@/features/requests/components/AnswerView.skeleton";
import { InboxPage } from "@/features/requests/components/InboxPage";
import { Page } from "@/ui/page";

export const metadata: Metadata = { title: "Questions for you · INCEPTIQ" };

// /inbox/ and /inbox/?q=Q-1042-05: useSearchParams needs a Suspense boundary in a static export.
export default function Inbox() {
  return (
    <Suspense
      fallback={
        <Page width="thread" busy>
          <AnswerViewSkeleton />
        </Page>
      }
    >
      <InboxPage />
    </Suspense>
  );
}
