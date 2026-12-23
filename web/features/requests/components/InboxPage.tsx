"use client";

// /inbox/ (approved screen 6): the questions routed to you across requests, and, with `?q=`, the one
// you're answering, phone first.
import { useSearchParams } from "next/navigation";
import { AnswerView } from "./AnswerView";
import { InboxList } from "./InboxList";

export function InboxPage() {
  const q = useSearchParams().get("q");
  return q ? <AnswerView key={q} questionId={q} /> : <InboxList />;
}
