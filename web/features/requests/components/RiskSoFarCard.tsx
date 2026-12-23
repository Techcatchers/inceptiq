// "Risk so far": the level, and the one sentence from code that sets it, with a link to the Risk tab.
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { RiskBadge } from "@/ui/risk-badge";
import { crHref } from "../helpers";
import type { Card as ForYouCard } from "../schemas";

type Props = { card: Extract<ForYouCard, { kind: "risk" }>; crId: string; focus: boolean };

export function RiskSoFarCard({ card, crId, focus }: Props) {
  const { risk } = card;
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>Risk so far</CardTitle>
        <span className="ml-auto">
          <RiskBadge
            level={risk.level}
            label={risk.label}
            provisional={risk.phase === "provisional"}
          />
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{card.reason}</p>
      </CardBody>
      <CardFooter>
        <TextLink href={crHref(crId, "risk")}>Why {risk.label}</TextLink>
      </CardFooter>
    </Card>
  );
}
