"use client";

// A follow-up notice as For you's focus card on the parent (ADR 0015 §13):
// the lineage mark (FileText on surface-muted), a
// title that says what it means for you, its time, the body (NoticeBody), then "You don't need to do
// anything." with Dismiss (ghost) and Open (secondary); no primary, the next step stays in the stage
// bar. A labelled region, never an alert. Shown means seen (once per mount). Dismiss holds its place
// with Undo through the notices' one store, shared with the bell; when the hold ends, focus moves to
// the next card's heading, or the tab's intro. `&at=notice-<id>` lands on its heading.
import { contractHref } from "@/features/contract/helpers";
import { Button, ButtonLink } from "@/ui/button";
import { Card, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { FileText } from "@/ui/icons";
import { crHref } from "../helpers";
import type { NoticeCard as Notice } from "../notice-schemas";
import { noticeOpen, noticeTitle } from "../notice-words";
import { noticeAnchor } from "../stage";
import { useMarkSeen, useNoticeHolds } from "../useNotices";
import { NoticeBody } from "./NoticeBody";
import { NoticeHeld } from "./NoticeHeld";
import { When } from "./When";
import { WithIds } from "./WithIds";

type Props = {
  card: Notice;
  focus: boolean;
  /** Says it in the tab's polite region. */
  onSay: (said: string) => void;
};

const TOUCH = "@max-[30rem]:h-11 @max-[30rem]:w-full";

/** Focus the heading after the strip, or the element before it (the tab's intro). */
function focusOnFrom(box: HTMLElement | null) {
  const next =
    box?.nextElementSibling?.querySelector<HTMLElement>("h2, h3") ??
    (box?.previousElementSibling as HTMLElement | null);
  if (!next) return;
  if (!next.hasAttribute("tabindex")) next.tabIndex = -1;
  next.focus();
}

export function NoticeCard({ card, focus, onSay }: Props) {
  const { holds, dismiss, undo, close } = useNoticeHolds();
  useMarkSeen([card.id]);
  const heading = noticeAnchor(card.id);
  const held = holds.held[card.id];
  if (holds.gone.includes(card.id)) return null;
  if (held)
    return (
      <NoticeHeld
        as="div"
        className="px-card-x rounded-lg"
        focusUndo={held === "card"}
        error={holds.errors[card.id]}
        onUndo={() => {
          undo(card.id);
          onSay("Notice restored.");
          requestAnimationFrame(() => document.getElementById(heading)?.focus());
        }}
        onClose={(hadFocus, box) => {
          if (hadFocus) focusOnFrom(box);
          close(card.id);
        }}
      />
    );
  const href =
    card.kind === "follow_up_started"
      ? crHref(card.follow_up.cr)
      : contractHref(card.by.cr, "overview", { v: String(card.by.version) });
  const error = holds.errors[card.id];
  return (
    <section aria-labelledby={heading} className="grid min-w-0">
      <Card variant={focus ? "focus" : "default"} className="@container">
        <CardHeader className="items-start">
          <span
            aria-hidden="true"
            className="bg-surface-muted text-ink grid size-8 shrink-0 place-items-center rounded-md"
          >
            <FileText className="size-4" />
          </span>
          <CardTitle id={heading} tabIndex={-1} className="flex-[1_1_16rem] pt-0.5 text-balance">
            <WithIds text={noticeTitle(card)} />
          </CardTitle>
          <span className="text-meta text-ink-muted ms-auto pt-1.5 tabular-nums @max-[30rem]:ms-0 @max-[30rem]:w-full @max-[30rem]:pt-0">
            <When at={card.at} />
          </span>
        </CardHeader>
        <NoticeBody card={card} />
        <CardFooter>
          <p className="text-meta text-ink-muted">You don&apos;t need to do anything.</p>
          <div className="ms-auto flex flex-wrap gap-2 @max-[30rem]:ms-0 @max-[30rem]:w-full @max-[30rem]:flex-col-reverse">
            <Button
              variant="ghost"
              aria-describedby={heading}
              className={TOUCH}
              onPress={() => {
                dismiss(card.id, "card");
                onSay("Notice dismissed.");
              }}
            >
              Dismiss
            </Button>
            <ButtonLink variant="secondary" href={href} className={TOUCH}>
              {noticeOpen(card)}
            </ButtonLink>
          </div>
          {error && (
            <p role="alert" className="text-meta text-danger w-full">
              {error}
            </p>
          )}
        </CardFooter>
      </Card>
    </section>
  );
}
