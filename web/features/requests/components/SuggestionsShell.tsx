// Home's suggestions: the list Recent uses (ui/row-list),
// so both share one card, header and row padding. One shell for every state, so its
// polite live region stays mounted and says what changed.
import type { ReactNode } from "react";
import { RowList } from "@/ui/row-list";

/** The section heading's id: focus moves to it when the last suggestion is dismissed. */
export const SUGGESTIONS_H = "suggestions-h";

export function SuggestionsShell({
  title,
  busy,
  controls,
  line,
  note,
  live = "",
  footer,
  children,
}: {
  title: string;
  busy?: boolean;
  controls?: ReactNode;
  line?: ReactNode;
  note?: { text: string; preparing?: boolean } | null;
  live?: string;
  /** Show more. */
  footer?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <RowList
      title={title}
      headingId={SUGGESTIONS_H}
      busy={busy}
      meta={controls}
      line={line}
      note={note}
      status={live}
      footer={footer}
    >
      {children}
    </RowList>
  );
}
