// One For you card, by kind (ADR 0004 §7). The first card on the tab is the focus card.
import type { DrawnCard } from "../for-you-cards";
import type { Cr } from "../schemas";
import { AnsweredCard } from "./AnsweredCard";
import { ApproveBehaviourCard } from "./ApproveBehaviourCard";
import { DecidedCard } from "./DecidedCard";
import { DepartmentCard } from "./DepartmentCard";
import { MentionedCard } from "./MentionedCard";
import { NoSignOffCard } from "./NoSignOffCard";
import { NothingCard } from "./NothingCard";
import { NoticeCard } from "./NoticeCard";
import { QuestionCard } from "./QuestionCard";
import { RiskSoFarCard } from "./RiskSoFarCard";
import { RunFailedCard } from "./RunFailedCard";
import { StaleCard } from "./StaleCard";
import { UnheldCard } from "./UnheldCard";
import { WaitingCard } from "./WaitingCard";

type Props = {
  card: DrawnCard;
  crId: string;
  focus: boolean;
  /** The requester, once the CR has loaded. */
  owner: Cr["owner"] | undefined;
  /** Something to announce in the tab's polite live region. */
  onSay: (said: string) => void;
  /** Archived: question cards read only (the API refuses answers anyway). */
  archived?: boolean;
};

/** The cards about departments and people (ADR 0014): who signs off, a department's questions, a
 * mention and an unmatched floor; and nothing to say. Null for the rest. */
function departmentCard(
  card: DrawnCard,
  { crId, focus, archived }: { crId: string; focus: boolean; archived?: boolean },
) {
  switch (card.kind) {
    case "no_sign_off":
      return <NoSignOffCard card={card} crId={crId} focus={focus} archived={archived} />;
    case "department":
      return <DepartmentCard card={card} crId={crId} focus={focus} />;
    case "mentioned":
      return <MentionedCard card={card} crId={crId} focus={focus} />;
    case "nothing":
      return <NothingCard focus={focus} />;
    default:
      return null;
  }
}

export function ForYouCard({ card, crId, focus, owner, onSay, archived }: Props) {
  if (card.kind === "follow_up_started" || card.kind === "contract_replaced")
    return <NoticeCard card={card} focus={focus} onSay={onSay} />;
  switch (card.kind) {
    case "question":
      return (
        <QuestionCard
          question={card.question}
          crId={crId}
          owner={owner}
          onAsked={onSay}
          readOnly={archived}
        />
      );
    case "waiting":
      return (
        <WaitingCard
          card={card}
          crId={crId}
          focus={focus}
          owner={owner}
          onSay={onSay}
          archived={archived}
        />
      );
    case "answered":
      return <AnsweredCard question={card.question} crId={crId} focus={focus} owner={owner} />;
    case "decided":
      return <DecidedCard card={card} focus={focus} />;
    case "run_failed":
      return <RunFailedCard card={card} owner={owner} archived={archived} />;
    case "risk":
      return <RiskSoFarCard card={card} crId={crId} focus={focus} />;
    case "approve_behaviour":
      return <ApproveBehaviourCard card={card} focus={focus} owner={owner} />;
    case "stale_snapshot":
      return <StaleCard card={card} focus={focus} />;
    case "unheld":
      return <UnheldCard card={card} crId={crId} focus={focus} />;
    default:
      return departmentCard(card, { crId, focus, archived });
  }
}
