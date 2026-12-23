// For you's stale-snapshot card (ADR 0015 §3):
// a contract closed since this CR simulated, so Approve and the close wait for Run again. The
// PROTOLAB mark, which contract closed and when, then who runs it again: the owner at the top (the
// stage's Run again; the card has no button), anyone else waits on them. The footer says what Run again
// costs in time. The words come from the card's baselines and `yours`; no figure is derived.
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { andList } from "../question-words";
import type { Card as ForYouCard } from "../schemas";
import { When } from "./When";

type Props = { card: Extract<ForYouCard, { kind: "stale_snapshot" }>; focus: boolean };

export function StaleCard({ card, focus }: Props) {
  const crs = [...new Set(card.baselines.map((b) => b.cr))];
  const one = crs.length === 1;
  const since = card.yours ? "you simulated" : "this request was simulated";
  const them = one ? "its" : "their";
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle className="flex-[1_1_16rem] text-balance">
          {andList(crs)} {one ? "was" : "were"} approved since {since}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <ul className="grid max-w-[62ch] gap-1">
          {card.baselines.map((b) => (
            <li key={`${b.cr}@${String(b.version)}`}>
              <span translate="no">{b.cr}</span>&apos;s contract v{b.version} was approved{" "}
              <When at={b.closed_at} />, after PROTOLAB simulated this request, so its results
              don&apos;t include the cases it signed.
            </li>
          ))}
        </ul>
        <p className="max-w-[62ch]">
          {card.yours
            ? `Run again, at the top, to include ${them} cases. Approve waits until then, so nothing is approved against an old picture of what's signed.`
            : `${card.owner.display_name} runs PROTOLAB again to include ${them} cases. Approve waits until then.`}
        </p>
      </CardBody>
      <CardFooter>
        <p className="text-meta text-ink-muted max-w-[62ch]">
          Run again calls the models again, and usually takes 15 to 27 minutes. These results stay
          until it finishes.
        </p>
      </CardFooter>
    </Card>
  );
}
