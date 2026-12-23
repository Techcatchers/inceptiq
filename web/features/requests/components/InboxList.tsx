"use client";

// The questions waiting on you, newest first (get_inbox), each linking to its answer view.
import { messageOf } from "@/lib/api/client";
import { EmptyState } from "@/ui/empty-state";
import { ErrorAlert } from "@/ui/error-alert";
import { Page, PageHeader } from "@/ui/page";
import { useInbox, useMe } from "../hooks";
import { InboxItemCard } from "./InboxItemCard";
import { InboxListSkeleton } from "./InboxList.skeleton";

export function InboxList() {
  const inbox = useInbox();
  const me = useMe();
  return (
    <Page width="thread" busy={inbox.isPending}>
      <PageHeader title="Questions for you" meta="Newest first" />
      {inbox.isPending && <InboxListSkeleton />}
      {inbox.isError && (
        <ErrorAlert
          title="Your questions didn't load"
          message={messageOf(inbox.error)}
          onRetry={() => void inbox.refetch()}
        />
      )}
      {inbox.data?.length === 0 && (
        <EmptyState title="Nothing waiting for you">
          Questions routed to you show up here the moment they&apos;re asked.
        </EmptyState>
      )}
      {inbox.data?.map((item) => (
        <InboxItemCard key={item.question.id} item={item} me={me} />
      ))}
    </Page>
  );
}
