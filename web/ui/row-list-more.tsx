"use client";

// Show more for a row list's footer (ui/row-list; Home's Recent and suggestions):
// the first `initial` rows, then each press adds `page` more, moves focus to the first new row
// and says "Showing N of M" in a polite region. The region is there from the start, empty until the
// first press, so it's heard. Not ui/show-more, which opens one block of detail in place.
import { useEffect, useEffectEvent, useState } from "react";
import { Button } from "./button";

/** `count` is the whole list. `focus(i)` focuses row i (the first new one) once it's drawn. `say`
 * announces through a live region the caller already has; without it, put `status` in RowList's. */
export function useShowMore(
  count: number,
  {
    initial,
    page = 10,
    focus,
    say,
    resetOn,
  }: {
    /** Absent: the whole list, no Show more and no region. */
    initial?: number;
    page?: number;
    focus: (index: number) => void;
    say?: (text: string) => void;
    /** When this changes (a new set arrived), back to the first `initial`. */
    resetOn?: unknown;
  },
) {
  const [limit, setLimit] = useState(initial ?? Infinity);
  const [focusAt, setFocusAt] = useState<number | null>(null);
  const [said, setSaid] = useState("");
  const [key, setKey] = useState(resetOn);
  if (key !== resetOn) {
    setKey(resetOn);
    setLimit(initial ?? Infinity);
    setFocusAt(null);
    setSaid("");
  }
  const shown = Math.min(limit, count);
  const onFocus = useEffectEvent(focus);
  useEffect(() => {
    if (focusAt !== null) onFocus(focusAt);
  }, [focusAt]);
  return {
    /** How many rows to draw: a held (dismissed) row in its place counts. */
    shown,
    /** RowList's `status`, when there's no `say`. */
    status: initial === undefined || say ? undefined : said,
    /** Null once every row shows. */
    more:
      shown < count
        ? () => {
            const text = `Showing ${String(Math.min(shown + page, count))} of ${String(count)}`;
            setFocusAt(shown);
            setLimit(shown + page);
            if (say) say(text);
            else setSaid(text);
          }
        : null,
  };
}

/** RowList's footer while `more` isn't null: a ghost Show more, its label on the rows' text edge.
 * `label` says how many when one press shows the rest ("Show 1 more"). */
export function ShowMoreRows({
  onPress,
  label = "Show more",
}: {
  onPress: () => void;
  label?: string;
}) {
  // -ml-2: the ghost's padding, so its label sits on the rows' text edge.
  return (
    <Button variant="ghost" className="-ml-2" onPress={onPress}>
      {label}
    </Button>
  );
}
