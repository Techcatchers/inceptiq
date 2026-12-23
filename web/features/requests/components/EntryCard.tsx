// One Conversation entry: who, the status it moved the request to, when, what was said, and the detail
// (what LOGIQ understood and couldn't tell, its questions, a round of answers) behind Show more. A
// cancel says who stopped LOGIQ; an edit keeps the earlier text (ADR 0008 §6) behind Show more. A
// reply's mentions show under it, one line per department, and each question says who it's with in
// plain words (ADR 0010 §6). Under a reply, where it came from and whether LOGIQ re-read it
// (ADR 0011 §6).
import { formatExact, formatRelative } from "@/lib/dates";
import { Card, CardBody, CardHeader } from "@/ui/card";
import { AtSign } from "@/ui/icons";
import { ShowMore } from "@/ui/show-more";
import { mentionName, mentionWords } from "../question-words";
import { entryParts } from "../run";
import type { Cr, Entry, Question } from "../schemas";
import { ActorLine } from "./ActorLine";
import { EntryQuestions } from "./EntryQuestions";
import { NotReadMark } from "./NotReadMark";
import { StatusChip } from "./StatusChip";
import { DOT } from "../helpers";

/** Under a reply, one line per department or person mentioned (ADR 0010 §2, ADR 0014 §5): "Mentioned Finance · asked Priya
 * Shah D1 and D4", or that nothing was waiting on it, so it was told. */
function mentionLines(entry: Entry, questions: Question[], owner: string | undefined) {
  if (entry.mentions.length === 0) return null;
  return (
    <ul className="grid gap-1">
      {entry.mentions.map((m) => (
        <li key={mentionName(m)} className="text-meta text-ink-muted flex items-start gap-1.5">
          <AtSign aria-hidden="true" className="mt-[0.0625rem] size-3.5 shrink-0" />
          <span>
            Mentioned <span className="text-ink font-medium">{mentionName(m)}</span>
            {mentionWords(m, questions, owner)}
          </span>
        </li>
      ))}
    </ul>
  );
}

type Props = {
  entry: Entry;
  me: string | null;
  owner: Cr["owner"] | undefined;
  /** Every question in the Conversation: who a mention asked. */
  questions: Question[];
};

export function EntryCard({ entry, me, owner, questions }: Props) {
  const role = entry.actor.kind === "person" ? entry.actor.role : null;
  const { lead, earlier } = entryParts(entry);
  return (
    <Card>
      <CardHeader className="flex-nowrap items-start">
        <ActorLine actor={entry.actor}>
          {role && <span className="text-meta text-ink-muted">{role}</span>}
          {entry.status && <StatusChip status={entry.status} />}
        </ActorLine>
        <time
          dateTime={entry.at}
          title={formatExact(entry.at)}
          className="text-meta text-ink-muted ml-auto shrink-0 self-start pt-1.5 whitespace-nowrap tabular-nums"
        >
          {formatRelative(entry.at)}
        </time>
      </CardHeader>
      <CardBody>
        {lead && <p className="max-w-[62ch]">{lead}</p>}
        {mentionLines(entry, questions, owner?.id)}
        <NotReadMark entry={entry} />
        {earlier && (
          <ShowMore label="Show the earlier text">
            <blockquote className="max-w-[72ch] [overflow-wrap:anywhere] whitespace-pre-line">
              {earlier}
            </blockquote>
          </ShowMore>
        )}
        {entry.understood && (
          <p className="max-w-[62ch]">
            <span className="font-medium">Understood:</span> {entry.understood}
          </p>
        )}
        {entry.cant_tell.length > 0 && (
          <ShowMore label={`What it can't tell yet (${String(entry.cant_tell.length)})`}>
            <ul className="grid list-disc gap-1 pl-5">
              {entry.cant_tell.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </ShowMore>
        )}
        <EntryQuestions questions={entry.questions} me={me} owner={owner} />
        {entry.answers.length > 0 && (
          <ul className="grid">
            {entry.answers.map((a) => (
              <li
                key={`${a.label}-${a.at}`} // a round can answer a label twice
                className="border-hairline grid grid-cols-[2.5rem_minmax(0,1fr)_auto] items-baseline gap-2 border-b py-2 last:border-b-0"
              >
                <span className="text-mono font-mono font-medium">{a.label}</span>
                <span>{a.text}</span>
                <span className="text-meta text-ink-muted tabular-nums">
                  {a.by.display_name.split(" ")[0]}
                  {DOT}
                  <time dateTime={a.at} title={formatExact(a.at)} className="whitespace-nowrap">
                    {formatRelative(a.at)}
                  </time>
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}
