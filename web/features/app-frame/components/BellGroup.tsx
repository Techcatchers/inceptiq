// One CR's group in the bell: its header (the ID and title, linking its For you, with how many
// questions wait; none, no count), then its questions, each linking its answer view, with when it was
// asked and a mark when it's read only (`can_answer` false, ADR 0014 §3), then its follow-up notices
// (BellNoticeRow). A single question still has its CR's header. Every row shares one grid, the last
// track Dismiss's, empty on a question, so the times line up at one x.
import { When } from "@/features/requests/components/When";
import { answerHref, crHref, possessive } from "@/features/requests/helpers";
import { Eye } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { BELL_ROW, type BellGroupOf } from "../bell";
import { BellNoticeRow } from "./BellNoticeRow";

type Props = { group: BellGroupOf; close: () => void; onSay: (said: string) => void };

export function BellGroup({ group, close, onSay }: Props) {
  const waiting = group.questions.length;
  return (
    <li className="border-hairline grid min-w-0 gap-1.5 border-b px-4 py-3 last:border-b-0">
      <div className={BELL_ROW}>
        <div className="flex min-w-0 items-baseline justify-between gap-3">
          <h3 className="min-w-0 truncate">
            <TextLink href={crHref(group.cr)} onPress={close} className="text-ink font-medium">
              <span className="font-mono" translate="no">
                {group.cr}
              </span>{" "}
              {group.title}
            </TextLink>
          </h3>
          {waiting > 0 && (
            <span className="text-meta text-ink-muted shrink-0 tabular-nums">
              {waiting} waiting
            </span>
          )}
        </div>
      </div>
      <ul className="grid gap-1.5">
        {group.questions.map(({ question: q, can_answer, raised_by }) => (
          <li key={q.id} className={BELL_ROW}>
            <div className="grid min-w-0 gap-0.5">
              <span className="flex items-baseline justify-between gap-3">
                <TextLink href={answerHref(q.id)} onPress={close} className="min-w-0">
                  {can_answer
                    ? `A question for ${q.department?.name ?? "you"}`
                    : `${q.department?.name ?? "Its department"} is asked ${q.label}`}
                </TextLink>
                {q.asked_at && (
                  <span className="text-meta text-ink-muted shrink-0 tabular-nums">
                    <When at={q.asked_at} />
                  </span>
                )}
              </span>
              <span className="text-meta text-ink-muted flex items-center gap-1.5">
                {!can_answer && (
                  <>
                    <Eye aria-hidden="true" className="size-3.5 shrink-0" />
                    <span>Read only ·</span>
                  </>
                )}
                <span>
                  <span className="font-mono">{q.label}</span> · from{" "}
                  {possessive(raised_by.display_name)} request
                </span>
              </span>
            </div>
          </li>
        ))}
        {group.notices.map((item) => (
          <BellNoticeRow key={item.notice.id} item={item} close={close} onSay={onSay} />
        ))}
      </ul>
    </li>
  );
}
