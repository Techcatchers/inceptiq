// A follow-up notice's body:
// only what the banner above doesn't say. Started: the follow-up's own words quoted, then who
// approves and signs it, or that it's paused. Replaced: what replaced what, then each fact as an icon
// plus words. Every word comes from notice-words.ts, over the API's fields.
import type { ReactNode } from "react";
import { CardBody } from "@/ui/card";
import { Check, CircleMinus, FileText, PenLine, type LucideIcon } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import type { NoticeCard, ReplacedCard, StartedCard } from "../notice-schemas";
import {
  changedFact,
  keptFact,
  leftOutFact,
  replacedLead,
  sameFact,
  whoSigns,
} from "../notice-words";
import { When } from "./When";
import { WithIds } from "./WithIds";

const TEXT = "max-w-[62ch] text-pretty";

function fact(key: string, Icon: LucideIcon, words: ReactNode) {
  return (
    <li key={key} className="grid max-w-[66ch] grid-cols-[1rem_minmax(0,1fr)] gap-2 text-pretty">
      <Icon aria-hidden="true" className="text-ink-muted mt-0.75 size-4" />
      <span>{words}</span>
    </li>
  );
}

function started(card: StartedCard) {
  const f = card.follow_up;
  return (
    <>
      <p className={`bg-surface rounded-md px-3 py-2 ${TEXT}`}>“{f.title}”</p>
      {f.archived ? (
        <p className={TEXT}>
          <strong className="font-medium">
            {f.archived_by && f.archived_at ? (
              <>
                Paused: {f.archived_by.display_name} archived it <When at={f.archived_at} />.
              </>
            ) : (
              "Paused: it's archived."
            )}
          </strong>{" "}
          Contract v{card.version} stays in force, and you&apos;ll see here if it carries on.
        </p>
      ) : (
        <>
          <p className={TEXT}>{whoSigns(card)}</p>
          <p className="text-meta text-ink-muted">You&apos;ll see here when it&apos;s approved.</p>
        </>
      )}
    </>
  );
}

function replaced(card: ReplacedCard) {
  const lead = replacedLead(card);
  const same = sameFact(card);
  const kept = keptFact(card);
  const changed = changedFact(card);
  return (
    <>
      <p className={TEXT}>
        {lead.before}
        <TextLink href={crHref(card.by.cr)}>
          <span translate="no" className="whitespace-nowrap">
            {card.by.cr}
          </span>
        </TextLink>
        {lead.after}
      </p>
      <ul className="grid gap-2">
        {same &&
          fact(
            "same",
            Check,
            <>
              <strong className="font-medium">{same.strong}</strong> <WithIds text={same.rest} />
            </>,
          )}
        {kept && fact("kept", FileText, kept)}
        {card.left_out.map((left) => {
          const words = leftOutFact(left, card.by.cr);
          return fact(
            `out-${left.signed_id}`,
            CircleMinus,
            <>
              <strong className="font-medium">{words.strong}</strong>{" "}
              <WithIds text={words.before} />
              {words.field && (
                <code translate="no" className="font-mono">
                  {words.field}
                </code>
              )}
              <WithIds text={words.after} />
            </>,
          );
        })}
        {changed && fact("changed", PenLine, <WithIds text={changed} />)}
      </ul>
    </>
  );
}

export function NoticeBody({ card }: { card: NoticeCard }) {
  return <CardBody>{card.kind === "follow_up_started" ? started(card) : replaced(card)}</CardBody>;
}
