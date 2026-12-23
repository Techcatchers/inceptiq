"use client";

// Conversation (approved screen 5): short entries, oldest first, each agent with its mark, and the reply
// box at the end. When the owner's reply reopens the request (ADR 0008 §1), the move shows as an entry
// ("Reopened"), and LOGIQ's re-read runs above the reply box until it's done.
import { EmptyState } from "@/ui/empty-state";
import { useConversation, useMe } from "../hooks";
import type { Cr } from "../schemas";
import { EntryCard } from "./EntryCard";
import { ReplyBox } from "./ReplyBox";
import { RunningCard } from "./RunningCard";
import { TabError } from "./TabError";
import { TabIntro } from "./TabIntro";
import { TabPanelsSkeleton } from "./TabPanels.skeleton";

export function ConversationTab({ id, cr }: { id: string; cr: Cr | undefined }) {
  const entries = useConversation(id);
  const me = useMe();
  if (entries.isPending) return <TabPanelsSkeleton />;
  if (entries.isError) {
    return (
      <TabError
        what="The conversation"
        error={entries.error}
        onRetry={() => void entries.refetch()}
      />
    );
  }
  const rereading = Boolean(cr?.run.rereading);
  const questions = entries.data.flatMap((e) => e.questions);
  return (
    <>
      <TabIntro>Oldest first</TabIntro>
      {entries.data.length === 0 ? (
        <EmptyState title="Nothing said yet">LOGIQ&apos;s first reading shows here.</EmptyState>
      ) : (
        entries.data.map((entry) => (
          <EntryCard key={entry.id} entry={entry} me={me} owner={cr?.owner} questions={questions} />
        ))
      )}
      {rereading && cr && <RunningCard cr={cr} rereading />}
      <ReplyBox crId={id} rereading={rereading} owner={Boolean(cr && me === cr.owner.id)} />
    </>
  );
}
