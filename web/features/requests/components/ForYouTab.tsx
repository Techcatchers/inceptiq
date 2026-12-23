"use client";

// For you (approved screen 5): what needs the person looking at it, one card per thing, the first one
// the focus. While LOGIQ is still reading the request (or reading it again after its owner replied),
// that comes first; the page polls until it's done. Once LOGIQ was stopped, the cancelled card is
// what For you has to say (ADR 0008 §6). What a card did (a department asked) is announced in the
// tab's polite live region, since the card itself leaves.
import { useState } from "react";
import { ApiError } from "@/lib/api/client";
import { EmptyState } from "@/ui/empty-state";
import { useForYou, useMe } from "../hooks";
import { cardKey, nothingAsked, shownCards, type DrawnCard } from "../for-you-cards";
import type { Cr } from "../schemas";
import type { RunControl } from "../useRunControl";
import { CancelledCard } from "./CancelledCard";
import { ForYouCard } from "./ForYouCard";
import { RunningCard } from "./RunningCard";
import { TabError } from "./TabError";
import { TabIntro } from "./TabIntro";
import { TabPanelsSkeleton } from "./TabPanels.skeleton";

type Props = { id: string; cr: Cr | undefined; ctl: RunControl };

/** The tab's meta line. A department's reader with only notices and decisions: nothing needs them. */
function introOf(actingAs: string | null, cards: DrawnCard[]): string {
  if (!actingAs) return "What's happening on this request";
  if (actingAs === "requirement owner") return "What needs you, as the requirement owner";
  return nothingAsked(cards)
    ? `Nothing needs you, in ${actingAs}`
    : `What needs you, as ${actingAs}`;
}

export function ForYouTab({ id, cr, ctl }: Props) {
  const forYou = useForYou(id);
  const me = useMe();
  const [said, say] = useState("");
  if (cr?.run.state === "running")
    return <RunningCard cr={cr} rereading={cr.run.rereading} stopping={ctl.stopping} />;
  if (cr?.run.state === "cancelled") return <CancelledCard cr={cr} me={me} ctl={ctl} />;
  if (forYou.isPending) return <TabPanelsSkeleton />;
  if (forYou.isError) {
    if (forYou.error instanceof ApiError && forYou.error.status === 404) return null;
    return <TabError what="For you" error={forYou.error} onRetry={() => void forYou.refetch()} />;
  }
  const cards = shownCards(forYou.data.cards);
  return (
    <>
      <TabIntro>{introOf(forYou.data.acting_as, cards)}</TabIntro>
      {cards.length === 0 ? (
        <EmptyState title="Nothing waiting for you">
          Questions and sign-offs routed to you show up here the moment they&apos;re asked.
        </EmptyState>
      ) : (
        cards.map((card, i) => (
          <ForYouCard
            key={`${card.kind}-${cardKey(card, i)}`}
            card={card}
            crId={id}
            focus={i === 0}
            owner={cr?.owner}
            onSay={say}
            archived={Boolean(cr?.archived)}
          />
        ))
      )}
      <p role="status" className="sr-only">
        {said}
      </p>
    </>
  );
}
