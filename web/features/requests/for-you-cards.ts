// The For you cards this screen draws so far. ADR 0012 §8.6's Sign and contract cards, and a waiting
// card that waits only on signatures, wait for their design (with the Contract page): the
// tab leaves them out, so the focus card and the empty state stay right meanwhile.
import type { Card } from "./schemas";

export type DrawnCard = Exclude<Card, { kind: "sign" | "contract" }>;

export const shownCards = (cards: Card[]): DrawnCard[] =>
  cards.filter(
    (c): c is DrawnCard =>
      c.kind !== "sign" && c.kind !== "contract" && !(c.kind === "waiting" && c.open.length === 0),
  );

const NOTICE_KINDS = new Set(["follow_up_started", "contract_replaced"]);
const QUIET_KINDS = new Set([...NOTICE_KINDS, "decided", "nothing"]);

/** A card's stable key part: its question's or notice's ID, else its place. */
export function cardKey(card: DrawnCard, i: number): string {
  if ("question" in card) return card.question.id;
  if (card.kind === "follow_up_started" || card.kind === "contract_replaced")
    return String(card.id);
  return String(i);
}

/** Only notices and what's decided: nothing asks the reader anything (the follow-up notices design's
 * intro, "Nothing needs you, in Sales Ops"). Only with a notice: other quiet tabs keep their words. */
export const nothingAsked = (cards: DrawnCard[]): boolean =>
  cards.some((c) => NOTICE_KINDS.has(c.kind)) && cards.every((c) => QUIET_KINDS.has(c.kind));
