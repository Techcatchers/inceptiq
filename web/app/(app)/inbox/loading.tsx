import { AnswerViewSkeleton } from "@/features/requests/components/AnswerView.skeleton";
import { Page } from "@/ui/page";

export default function Loading() {
  return (
    <Page width="thread" busy>
      <AnswerViewSkeleton />
    </Page>
  );
}
