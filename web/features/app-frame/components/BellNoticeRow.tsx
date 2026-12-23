"use client";

// A follow-up notice in its CR's bell group:
// a question row's two lines, the link (to the parent's For you, landing on the notice's
// card) and its time, then a meta line with FileText; the shared Dismiss track holds the X. Dismiss
// holds the row with Undo through the notices' one store, shared with For you's card; Undo puts focus
// back on the row's Dismiss, and when the hold ends, focus moves to the next link in the bell, or to
// its heading.
import { crHref } from "@/features/requests/helpers";
import { NoticeHeld } from "@/features/requests/components/NoticeHeld";
import { When } from "@/features/requests/components/When";
import { WithIds } from "@/features/requests/components/WithIds";
import type { NoticeItem } from "@/features/requests/notice-schemas";
import { noticeMeta, noticeTitle } from "@/features/requests/notice-words";
import { noticeAnchor } from "@/features/requests/stage";
import { useNoticeHolds } from "@/features/requests/useNotices";
import { Button } from "@/ui/button";
import { FileText, X } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { BELL_ROW } from "../bell";

/** The next link in the bell after `box`, or the bell's heading. */
function focusOnFrom(box: HTMLElement | null) {
  const bell = box?.closest<HTMLElement>("[role=dialog]");
  if (!box || !bell) return;
  const next = [...bell.querySelectorAll<HTMLElement>("a[href]")].find(
    (a) => box.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING,
  );
  (next ?? bell.querySelector<HTMLElement>("h2"))?.focus();
}

type Props = { item: NoticeItem; close: () => void; onSay: (said: string) => void };

const dismissId = (id: number) => `bell-dismiss-${String(id)}`;

export function BellNoticeRow({ item, close: closeBell, onSay }: Props) {
  const { holds, dismiss, undo, close } = useNoticeHolds();
  const { notice } = item;
  const held = holds.held[notice.id];
  if (holds.gone.includes(notice.id)) return null;
  if (held)
    return (
      <NoticeHeld
        as="li"
        className="-mx-2 rounded-md px-3"
        focusUndo={held === "bell"}
        error={holds.errors[notice.id]}
        onUndo={() => {
          undo(notice.id);
          onSay("Notice restored.");
          // Undo unmounts with the hold: focus the restored row's Dismiss, never the page.
          requestAnimationFrame(() => document.getElementById(dismissId(notice.id))?.focus());
        }}
        onClose={(hadFocus, box) => {
          if (hadFocus) focusOnFrom(box);
          close(notice.id);
        }}
      />
    );
  const title = noticeTitle(notice);
  const meta = noticeMeta(notice);
  const metaId = `bell-notice-${String(notice.id)}`;
  const error = holds.errors[notice.id];
  return (
    <li className={BELL_ROW}>
      <div className="grid min-w-0 gap-0.5">
        <span className="flex items-baseline justify-between gap-3">
          <TextLink
            href={crHref(item.cr_id, "foryou", { at: noticeAnchor(notice.id) })}
            onPress={closeBell}
            describedBy={metaId}
            className="min-w-0 text-pretty"
          >
            <WithIds text={title} />
          </TextLink>
          <span className="text-meta text-ink-muted shrink-0 tabular-nums">
            <When at={notice.at} />
          </span>
        </span>
        <span id={metaId} className="text-meta text-ink-muted flex items-start gap-1.5 text-pretty">
          <FileText aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
          {meta.archivedAt ? (
            <span>
              Archived <When at={meta.archivedAt} /> · <WithIds text={meta.text} />
            </span>
          ) : (
            <span>
              <WithIds text={meta.text} />
            </span>
          )}
        </span>
        {error && (
          <span role="alert" className="text-meta text-danger">
            {error}
          </span>
        )}
      </div>
      <Button
        id={dismissId(notice.id)}
        isIconOnly
        variant="ghost"
        aria-label={`Dismiss: ${title}`}
        onPress={() => {
          dismiss(notice.id, "bell");
          onSay("Notice dismissed.");
        }}
        className="text-ink-muted -mt-1 size-7 min-w-0 rounded-md p-0 [&_svg]:size-3.5"
      >
        <X aria-hidden="true" />
      </Button>
    </li>
  );
}
