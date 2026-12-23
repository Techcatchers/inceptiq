// One question in the inbox. Its title is the question card's words (ADR 0010 §6): "LOGIQ asks you",
// "LOGIQ asks you, for Finance", and an approval, "Approve Sofia's answer for Finance". A proposal says
// which department it needs; an approval, what the requester stated. A department's question the
// caller can see but not answer yet (`can_answer` false, ADR 0014 §3) is read only: View, not Answer.
import { formatClock } from "@/lib/dates";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Building2, CircleDashed, Clock } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { answerHref, possessive } from "../helpers";
import { inboxWords } from "../question-words";
import type { InboxItem } from "../schemas";

export function InboxItemCard({ item, me }: { item: InboxItem; me: string | null }) {
  const q = item.question;
  const words = inboxWords(q, me, item.raised_by.id);
  const readOnly = !item.can_answer;
  const dept = q.department?.name ?? "Its department";
  return (
    <Card>
      <CardHeader>
        <CardTitle>{readOnly ? `${dept} is asked ${q.label}` : words.title}</CardTitle>
        {q.asked_at && (
          <span className="text-meta text-ink-muted ml-auto tabular-nums">
            {formatClock(q.asked_at)}
          </span>
        )}
      </CardHeader>
      <CardBody>
        <p>{q.text}</p>
        {readOnly && (
          <p className="text-meta text-ink-muted flex items-center gap-1.5">
            <Clock aria-hidden="true" className="size-3.5 shrink-0" />
            {q.assignee
              ? `Waiting for ${q.assignee.display_name}, who answers it for ${dept}.`
              : "Waiting for its sign-off people to answer or assign it. You're told if it's assigned to you."}
          </p>
        )}
        {words.needs && (
          <p className="text-meta text-ink-muted flex items-center gap-1.5">
            <Building2 aria-hidden="true" className="size-3.5 shrink-0" />
            <span>
              Needs <span className="text-ink font-medium">{words.needs}</span> to decide
            </span>
          </p>
        )}
        {words.stated && (
          <p className="text-meta text-ink-muted flex items-center gap-1.5">
            <CircleDashed aria-hidden="true" className="size-3.5 shrink-0" />
            <span>
              {possessive(words.stated.by)} answer:{" "}
              <span className="text-ink font-medium">{words.stated.value}</span>
            </span>
          </p>
        )}
        <p className="text-meta text-ink-muted">
          <span className="font-mono">{item.cr_id}</span> ·{" "}
          <span className="font-mono">{q.label}</span> ·{" "}
          {item.raised_by.id === me
            ? "your request"
            : `${possessive(item.raised_by.display_name)} request`}
        </p>
      </CardBody>
      <CardFooter>
        <TextLink href={answerHref(q.id)}>
          {readOnly ? "View" : words.verb} {q.label}
          <span className="sr-only"> on {item.cr_id}</span>
        </TextLink>
      </CardFooter>
    </Card>
  );
}
