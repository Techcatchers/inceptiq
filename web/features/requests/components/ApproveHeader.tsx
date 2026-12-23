// The generic approve card's header: PROTOLAB's mark and "Approve the behaviour" (or who approves),
// the heading Approve's result focuses. None in Simulate's Approve section, whose heading names it.
import { AgentMark } from "@/ui/agent-mark";
import { CardHeader, CardTitle } from "@/ui/card";
import { APPROVE_ID } from "../stage";

export function ApproveHeader(props: { untitled?: boolean; owner: boolean; name: string }) {
  if (props.untitled) return null;
  return (
    <CardHeader>
      <AgentMark agent="PROTOLAB" />
      <CardTitle id={APPROVE_ID} tabIndex={-1}>
        {props.owner ? "Approve the behaviour" : `${props.name} approves the behaviour`}
      </CardTitle>
    </CardHeader>
  );
}
