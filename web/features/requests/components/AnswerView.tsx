"use client";

// Answering one question (approved screen 6, built phone first): back to the request, whose request it
// is, the question card, and Send answer at touch height. Once saved, the saved view replaces it.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { EmptyState } from "@/ui/empty-state";
import { ErrorAlert } from "@/ui/error-alert";
import { ChevronLeft } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { Page } from "@/ui/page";
import { crHref } from "../helpers";
import { useInbox } from "../hooks";
import type { Question } from "../schemas";
import { AnswerSaved } from "./AnswerSaved";
import { AnswerViewSkeleton } from "./AnswerView.skeleton";
import { QuestionCard } from "./QuestionCard";

export function AnswerView({ questionId }: { questionId: string }) {
  const inbox = useInbox();
  const [saved, setSaved] = useState<{ question: Question; crId: string } | null>(null);
  const found = inbox.data?.find((i) => i.question.id === questionId);
  // Kept once shown: saving refetches every inbox (the bell's project one too), and the first to land
  // drops the answered question before the save's own callback runs, which would unmount the form.
  const [shown, setShown] = useState(found);
  if (found && found !== shown) setShown(found);
  const item = found ?? shown;
  if (saved) return <AnswerSaved question={saved.question} crId={saved.crId} />;
  return (
    <Page width="thread" busy={inbox.isPending}>
      {inbox.isPending && <AnswerViewSkeleton />}
      {inbox.isError && (
        <ErrorAlert
          title="The question didn't load"
          message={messageOf(inbox.error)}
          onRetry={() => void inbox.refetch()}
        />
      )}
      {inbox.data && !item && (
        <EmptyState
          title="Nothing waiting for you"
          action={<TextLink href="/inbox/">See your questions</TextLink>}
        >
          This question isn&apos;t waiting on you: it may be answered already, or asked of someone
          else.
        </EmptyState>
      )}
      {item && (
        <>
          <TextLink
            href={crHref(item.cr_id)}
            muted
            className="inline-flex w-fit items-center gap-1 no-underline"
          >
            <ChevronLeft aria-hidden="true" className="size-4" />
            <span className="font-mono">{item.cr_id}</span>
          </TextLink>
          <blockquote className="bg-surface-muted grid gap-1 rounded-md px-4 py-3">
            <p className="text-meta text-ink-muted">
              From {item.raised_by.display_name}&apos;s request, {formatClock(item.raised_at)}
            </p>
            <p>&ldquo;{item.cr_text}&rdquo;</p>
          </blockquote>
          <QuestionCard
            question={item.question}
            crId={item.cr_id}
            owner={item.raised_by}
            phone
            onSaved={(question) => {
              setSaved({ question, crId: item.cr_id });
            }}
          />
        </>
      )}
    </Page>
  );
}
